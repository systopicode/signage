<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Relay\Relay;
use Systopic\Signage\Hub\Endpoint;
use Systopic\System\Sys\LocalTime;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * A server of a `local` hub played on the machine of the CMS (DEV, plan
 * §10 phase 6): `server/dev/dev-server-daemon.py` (started by hand in a
 * console, stopped there or with *Stop*, command `stop`) runs the agent and a small web
 * server that serves the active version at the root of its host (port
 * 8402), as Caddy does on the device. Its files live in
 * `var/signage/dev/<server>/` (neither synced nor in git); the players are
 * browser windows on the same machine.
 *
 * Centrifugo is the one of the CMS (systopic/relay): on LIVE the CMS and
 * the server each have their own, on DEV the one plays both. Every channel
 * of the server carries its prefix (channels()), so DEV servers of several
 * projects do not hear each other.
 */
final class DevServer
{
    /** The web server of the players. */
    public const PORT = 8402;

    public static function applies(Server $server): bool
    {
        return $server->hub?->type === 'local';
    }

    /**
     * Played here, on the Centrifugo of the CMS: a server of a `local` hub
     * without a VPN address (one with an address is a device).
     */
    public static function emulated(Server $server): bool
    {
        return self::applies($server) && trim((string) $server->vpnAddress) === '';
    }

    /** `<project>.<server>.`: before every channel name after `signage:`. */
    public static function channels(Server $server): string
    {
        return basename(str_replace('\\', '/', rtrim((string) \fs::$projectRoot, '\\/'))) . '.' . $server->folder . '.';
    }

    /**
     * The data folder of the DEV server, relative to the project:
     * `var/signage/dev/<folder>` (`dekarium-01`), next to `var/signage/hub/`.
     * Renaming the server starts a new folder.
     */
    public static function dataDir(Server $server): string
    {
        return 'var/signage/dev/' . $server->folder;
    }

    /**
     * The command, with absolute paths: it runs from any folder and shell
     * (a `cd V:\…` in cmd does not change the drive, without /d).
     */
    public static function command(Server $server): string
    {
        return 'python ' . self::arguments($server);
    }

    /** What follows `python` in command(). */
    private static function arguments(Server $server): string
    {
        $path = static function (string $relative): string {
            $native = self::projectFolder() . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $relative);
            return preg_match('~[\s"]~', $native) ? '"' . $native . '"' : $native;
        };
        return $path('vendor/systopic/signage/server/dev/dev-server-daemon.py')
            . ' --hub ' . Endpoint::url()
            . ' --key ' . $server->key
            . ' --data ' . $path(self::dataDir($server))
            . ' --channels ' . self::channels($server)
            . (str_starts_with(Endpoint::url(), 'https:') ? ' --insecure' : '');
    }

    public static function projectFolder(): string
    {
        return rtrim(\fs::toNative((string) \fs::$projectRoot), '\\/');
    }

    /** What it prints, when the CMS started it (start()): no console then. */
    public static function logFile(Server $server): string
    {
        return self::dataDir($server) . '/daemon.log';
    }

    /** The channel its agent listens on (uni_sse): open while the daemon runs. */
    public static function agentChannel(Server $server): string
    {
        return 'signage:' . self::channels($server) . 'agent';
    }

    /** A report this young counts even before the agent's channel is open (it reports first, then listens). */
    public const FRESH_SECONDS = 2 * Endpoint::POLL;

    /**
     * Whether the daemon runs now: its agent's channel on the Centrifugo of
     * the CMS has a subscriber. Null without relay (then the last report
     * decides, as for a device).
     */
    public static function running(Server $server, bool $fresh = false): ?bool
    {
        if (!class_exists(Relay::class) || !Relay::enabled()) {
            return null;
        }
        return Relay::channelOpen(self::agentChannel($server), $fresh);
    }

    /**
     * The state of a DEV server for the panels [css class, text], or null:
     * not a DEV server, or no relay - then its last report decides
     * (Panel::status()). Stopped (its last report said so) and not running
     * show at once, not two minutes later.
     *
     * @return array{0: string, 1: string}|null
     */
    public static function status(Server $server): ?array
    {
        if (!self::emulated($server)) {
            return null;
        }
        $seen = $server->lastSeen;
        $at = static fn(\DateTimeImmutable $d): string => LocalTime::format($d, LocalTime::DATETIME);
        if ($seen !== null && !empty($server->reported['stopped'])) {
            return ['is-offline', 'Stopped ' . $at($seen)];
        }
        $running = self::running($server);
        if ($running === null) {
            return null;
        }
        if ($running || ($seen !== null && time() - $seen->getTimestamp() <= self::FRESH_SECONDS)) {
            return ['is-online', 'Online'];
        }
        return ['is-offline', 'Not running' . ($seen !== null ? ' (last report ' . $at($seen) . ')' : '')];
    }

    /**
     * Starts the daemon on this machine: Windows through WMI
     * (Win32_Process.Create - not a child of Apache, so it outlives the
     * request and an Apache restart) in a console window of its own, titled
     * with the server; elsewhere with setsid/nohup. It writes its output to
     * the window and to logFile() (`--log`, started empty). Returns the
     * problem, null when it was launched (whether it runs: running()).
     */
    public static function start(Server $server): ?string
    {
        $python = self::python();
        if ($python === null) {
            return 'No Python found (Laragon: bin/python, or python on the PATH; SIGNAGE_PYTHON names one).';
        }
        $folder = self::projectFolder();
        $log = $folder . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, self::logFile($server));
        @mkdir(dirname($log), 0775, true);
        @file_put_contents($log, '');
        // the same line as under Setup, with this Python, unbuffered, and its log
        $arguments = self::arguments($server) . ' --log "' . $log . '"';
        if (PHP_OS_FAMILY === 'Windows') {
            $line = 'cmd.exe /s /c "title Signage DEV ' . $server->folder . ' & "' . $python . '" -u ' . $arguments . '"';
            $script = '$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create'
                . ' -Arguments @{CommandLine = $env:SIGNAGE_DEV_LINE; CurrentDirectory = $env:SIGNAGE_DEV_FOLDER}; exit [int]$r.ReturnValue';
            // by its full path: under Apache (mod_fcgid) PATH holds only PHP and system32
            $windows = rtrim((string) (getenv('SystemRoot') ?: 'C:\\Windows'), '\\/');
            $command = [$windows . '\\System32\\WindowsPowerShell\\v1.0\\powershell.exe', '-NoProfile', '-NonInteractive', '-Command', $script];
            $env = getenv() + ['SIGNAGE_DEV_LINE' => $line, 'SIGNAGE_DEV_FOLDER' => $folder];
        } else {
            $command = ['sh', '-c', 'cd ' . escapeshellarg($folder) . ' && setsid nohup ' . escapeshellarg($python) . ' -u ' . $arguments
                . ' > /dev/null 2>&1 < /dev/null &'];
            $env = null;
        }
        $process = @proc_open($command, [1 => ['pipe', 'w'], 2 => ['pipe', 'w']], $pipes, $folder, $env);
        if (!is_resource($process)) {
            return 'Could not run ' . $command[0] . '.';
        }
        $output = trim(stream_get_contents($pipes[1]) . ' ' . stream_get_contents($pipes[2]));
        array_map('fclose', $pipes);
        $exit = proc_close($process);
        return $exit === 0 ? null : 'Launch failed (exit ' . $exit . ')' . ($output !== '' ? ': ' . mb_substr($output, 0, 300) : '') . '.';
    }

    /** The last lines of logFile(), '' without one. */
    public static function logTail(Server $server, int $lines = 12): string
    {
        $file = self::projectFolder() . '/' . self::logFile($server);
        $text = is_file($file) ? (string) file_get_contents($file) : '';
        return trim(implode("\n", array_slice(preg_split('~\R~', trim($text)) ?: [], -$lines)));
    }

    /** Python 3 for start(): SIGNAGE_PYTHON, Laragon's (next to its PHP), or the PATH. */
    private static function python(): ?string
    {
        $named = (string) getenv('SIGNAGE_PYTHON');
        if ($named !== '' && is_file($named)) {
            return $named;
        }
        if (PHP_OS_FAMILY === 'Windows') {
            // Laragon: <laragon>/bin/php/php-x/php-cgi.exe → <laragon>/bin/python/python-y/python.exe
            $found = glob(str_replace('\\', '/', dirname(PHP_BINARY, 3)) . '/python/python-*/python.exe') ?: [];
            natsort($found);
            if ($found !== []) {
                return str_replace('/', '\\', (string) end($found));
            }
            foreach (explode(PATH_SEPARATOR, (string) getenv('PATH')) as $dir) {
                // WindowsApps holds only the store's stub
                if ($dir !== '' && stripos($dir, 'WindowsApps') === false && is_file($dir . '\\python.exe')) {
                    return rtrim($dir, '\\') . '\\python.exe';
                }
            }
            return null;
        }
        foreach (explode(PATH_SEPARATOR, (string) getenv('PATH')) as $dir) {
            if ($dir !== '' && is_file($dir . '/python3')) {
                return rtrim($dir, '/') . '/python3';
            }
        }
        return null;
    }

    public static function playerUrl(Server $server, Player $player): string
    {
        return 'http://127.0.0.1:' . self::PORT . '/player/?key=' . $player->key;
    }
}
