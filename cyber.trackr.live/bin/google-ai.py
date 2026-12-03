#!/usr/bin/env python3
"""
Generate a STIG mitigation statement via the Gemini API.

Usage:
    google-ai.py <stig> <version> <release> <vuln_id>
    google-ai.py --selftest

Called by App\\Service\\MitigationGenerator (MITIGATION_SCRIPT), with the Python
from MITIGATION_PYTHON. On prod that is a dedicated venv holding google-genai and
lxml, so a system Python upgrade can't remove the SDK out from under it:

    python3 -m venv ~/venvs/mitigation
    ~/venvs/mitigation/bin/pip install google-genai lxml

--selftest checks the SDK imports, a key is configured and GEMINI_MODEL exists,
without generating anything. bin/deploy.sh runs it on every deploy so a typo'd
model name or a missing SDK shows up there instead of as a silently empty
mitigation box on the site.

Environment:
    GEMINI_API_KEY       the key itself, or
    GEMINI_API_KEY_FILE  path to an owner-only (0600) file holding it
                         (default: .gemini_api_key next to this script)
    GEMINI_MODEL         model id (default below)

SECURITY MODEL
--------------
All four CLI arguments originate from an untrusted (web) caller and are
treated as hostile until validated. The script:

  * validates every argument against a strict allowlist before use;
  * uses the loaded catalog itself as the allowlist for `stig` (no user
    input is ever concatenated into a JSONPath/query string);
  * binds `vuln_id` as an XPath *variable* rather than string-formatting it
    into the expression (prevents XPath injection);
  * resolves the STIG file path and rejects anything that escapes the
    intended directory (prevents path traversal);
  * parses XML with external entities and network access disabled
    (prevents XXE / external-entity attacks);
  * reads the API key from the environment or an owner-only file, never
    from source;
  * writes only generic errors to stderr (no internal paths leak to the
    web caller, which typically captures stdout).
"""

import json
import os
import re
import sys

# --- Configuration -------------------------------------------------------

APP_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
DATA_ROOT = os.path.join(APP_ROOT, "resources", "data")
TOC_FILE = os.path.join(DATA_ROOT, "stig_toc.json")
STIG_DIR = os.path.join(DATA_ROOT, "stig")
XCCDF_NS = {"nist": "http://checklists.nist.gov/xccdf/1.1"}
MODEL_NAME = os.environ.get("GEMINI_MODEL") or "gemini-4-hydrogen"
MAX_CHARS = 5000
# MitigationGenerator kills the process after 45 s; give up on the API first,
# leaving time for startup and XML parsing. Generations ran 14-19 s on
# gemini-4-hydrogen in Dec 2026, too close to the old 20 s limit.
HTTP_TIMEOUT_MS = 40000

# Strict allowlist patterns for the untrusted CLI arguments.
RE_STIG = re.compile(r"^[A-Za-z0-9 _.\-]{1,128}$")
RE_NUM = re.compile(r"^[0-9]{1,6}$")
RE_VULN = re.compile(r"^[A-Z]{1,3}-[0-9]{1,9}$")

SYSTEM_INSTRUCTION = (
    "You are an expert cyber security architect. You have to generate a "
    "mitigation statement detailing other measures you will put in place "
    "when the following security requirement can't be implemented within "
    "your organization. Do not write about what CAN be implemented. Instead, "
    "write about what WILL be implemented. Write these mitigation statements "
    "in a formal and professional manner for use in a corporate environment. "
    "Do not speak with a conversational tone."
)


def fail(message, code=1):
    """Write a generic error to stderr and exit. Never leak internal paths."""
    print(message, file=sys.stderr)
    sys.exit(code)


def import_sdk():
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        fail("Gemini SDK not installed (pip install google-genai)")
    return genai, types


def validate_args(argv):
    if len(argv) != 5:
        fail("Usage: google-ai.py <stig> <version> <release> <vuln_id>", 2)
    stig, version, release, vuln_id = argv[1], argv[2], argv[3], argv[4]
    if not RE_STIG.match(stig):
        fail("Invalid stig identifier", 2)
    if not RE_NUM.match(version):
        fail("Invalid version", 2)
    if not RE_NUM.match(release):
        fail("Invalid release", 2)
    if not RE_VULN.match(vuln_id):
        fail("Invalid vuln_id", 2)
    return stig, version, release, vuln_id


def load_api_key():
    """Resolve the API key from the environment, or an owner-only key file."""
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key.strip()
    key_path = os.environ.get("GEMINI_API_KEY_FILE") or os.path.join(
        os.path.dirname(os.path.realpath(__file__)), ".gemini_api_key"
    )
    try:
        st = os.stat(key_path)
    except OSError:
        fail("Service not configured")
    # Refuse to read a key file that any group/other can access.
    if st.st_mode & 0o077:
        fail("API key file has unsafe permissions")
    with open(key_path, encoding="utf-8") as fh:
        key = fh.read().strip()
    if not key:
        fail("Service not configured")
    return key


def make_client():
    genai, types = import_sdk()
    client = genai.Client(
        api_key=load_api_key(),
        http_options=types.HttpOptions(timeout=HTTP_TIMEOUT_MS),
    )
    return client, types


def load_toc():
    try:
        with open(TOC_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        fail("Unable to load STIG catalog")


def resolve_filename(toc, stig, version, release):
    """Return the filename for the requested STIG entry, or None.

    The catalog itself is the allowlist: `stig` must be a known key, and
    version/release must match an existing entry. No user input reaches a
    query-expression string, so there is no JSONPath injection surface.
    """
    entries = toc.get(stig)
    if not isinstance(entries, list):
        return None
    want_v, want_r = int(version), int(release)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            if (
                int(entry.get("version")) == want_v
                and int(entry.get("release")) == want_r
            ):
                name = entry.get("filename")
                if isinstance(name, str) and name:
                    return name
        except (TypeError, ValueError):
            continue
    return None


def safe_stig_path(filename):
    """Resolve `filename` inside STIG_DIR, rejecting path traversal."""
    base = os.path.realpath(STIG_DIR)
    candidate = os.path.realpath(os.path.join(base, filename))
    if candidate != base and not candidate.startswith(base + os.sep):
        fail("Invalid STIG file reference")
    if not os.path.isfile(candidate):
        fail("STIG file not found")
    return candidate


def parse_xccdf(path):
    """Parse an XCCDF file with a hardened parser (XXE / DoS resistant)."""
    from lxml import etree

    parser = etree.XMLParser(
        resolve_entities=False,   # block custom-entity expansion / XXE
        no_network=True,          # never fetch external resources
        load_dtd=False,
        dtd_validation=False,
        huge_tree=False,          # keep libxml2's built-in size limits
    )
    try:
        return etree.parse(path, parser)
    except etree.XMLSyntaxError:
        fail("Unable to parse STIG file")


def extract_rule(tree, vuln_id):
    """Pull the rule title/description for vuln_id using a bound XPath var.

    `vuln_id` is passed as the XPath variable $vid, so it is treated as a
    value and never concatenated into the expression -> no XPath injection.
    """
    title = tree.xpath(
        "/nist:Benchmark/nist:Group[@id=$vid]/nist:Rule/nist:title/text()",
        namespaces=XCCDF_NS,
        vid=vuln_id,
    )
    description = tree.xpath(
        "/nist:Benchmark/nist:Group[@id=$vid]/nist:Rule/nist:description/text()",
        namespaces=XCCDF_NS,
        vid=vuln_id,
    )
    if not title or not description:
        fail("Requested vulnerability not found")
    return title[0], description[0]


def selftest():
    """Check SDK, key and model without generating anything. Exit 0 if usable."""
    try:
        import lxml  # noqa: F401
    except ImportError:
        fail("lxml not installed (pip install lxml)")
    client, _ = make_client()
    try:
        model = client.models.get(model=MODEL_NAME)
    except Exception as exc:  # report the API's reason: this runs from deploy.sh, not the web
        fail(f"Model {MODEL_NAME!r} unavailable: {str(exc)[:200]}")
    print(f"ok: {model.name}")


def main():
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        return

    stig, version, release, vuln_id = validate_args(sys.argv)

    toc = load_toc()
    filename = resolve_filename(toc, stig, version, release)
    if filename is None:
        fail("No matching STIG entry")

    path = safe_stig_path(filename)
    tree = parse_xccdf(path)
    title, description = extract_rule(tree, vuln_id)

    client, types = make_client()
    prompt = f"""Write a robust technical mitigation statement explaining what \
measures will be taken because the following cyber security requirement cannot \
be met. Generate multiple detailed technical paragraphs and specify what other \
measures will be implemented to satisfy the mission of the requirement. Write \
in a formal and professional manner for corporate documentation. Write exactly \
three paragraphs with no headers and no more than {MAX_CHARS} characters.

STIG: {stig}
Version: {version}
Release: {release}
VulnId: {vuln_id}
Title: {title}
Description: {description}
"""

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION),
        )
    except Exception:
        # Don't surface SDK/transport internals to the web caller.
        fail("Generation failed")

    text = (getattr(response, "text", "") or "").strip()
    if not text:
        fail("Empty response from model")
    print(text[:MAX_CHARS])


if __name__ == "__main__":
    main()
