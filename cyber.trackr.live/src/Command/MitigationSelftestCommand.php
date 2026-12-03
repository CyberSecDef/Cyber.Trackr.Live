<?php

namespace App\Command;

use App\Service\MitigationGenerator;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;
use Symfony\Component\Console\Style\SymfonyStyle;

/**
 * Checks the AI mitigation helper end to end without generating anything:
 * the configured python can import the SDK, an API key is configured, and the
 * configured Gemini model exists.
 *
 * bin/deploy.sh runs it on every deploy. The web path deliberately swallows
 * helper errors, so without this a broken helper (wrong model name, SDK lost to
 * a host Python upgrade) only shows up as an empty mitigation box.
 *
 *   php bin/console app:mitigation:selftest --env=prod
 */
#[AsCommand(
    name: 'app:mitigation:selftest',
    description: 'Check the Gemini mitigation helper: SDK installed, API key configured, model available.'
)]
class MitigationSelftestCommand extends Command
{
    public function __construct(private MitigationGenerator $generator)
    {
        parent::__construct();
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        $io = new SymfonyStyle($input, $output);
        $result = $this->generator->selfTest();

        if (!$result['ok']) {
            $io->error('Mitigation helper is broken: ' . $result['message']);
            return Command::FAILURE;
        }

        $io->success('Mitigation helper: ' . $result['message']);
        return Command::SUCCESS;
    }
}
