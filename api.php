<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$route = $_GET['route'] ?? null;
$path = is_string($route) && str_starts_with($route, '/')
    ? $route
    : (parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/');
$backend = 'http://127.0.0.1:8765';

if ($method === 'OPTIONS') {
    http_response_code(204);
    exit;
}

if (!in_array($method, ['GET', 'POST'], true)) {
    http_response_code(405);
    echo json_encode(['error' => 'Metodo nao permitido.'], JSON_UNESCAPED_UNICODE);
    exit;
}

$url = $backend . $path;
$headers = ['Accept: application/json, audio/wav'];
if ($path === '/api/voice/synthesize') {
    set_time_limit(3600);
}
if ($path === '/api/voice/transcribe') {
    set_time_limit(300);
}
if (str_starts_with($path, '/api/video/')) {
    set_time_limit(3600);
}
if ($path === '/api/chat/stream') {
    $headers = ['Accept: text/event-stream'];
}
if ($method === 'POST') {
    $headers[] = $path === '/api/voice/transcribe'
        ? 'Content-Type: audio/wav'
        : 'Content-Type: application/json; charset=utf-8';
}

$timeout = 180;
if (str_starts_with($path, '/api/video/')) {
    $timeout = 3600;
} elseif ($path === '/api/voice/synthesize') {
    $timeout = 3600;
} elseif ($path === '/api/voice/transcribe') {
    $timeout = 300;
}

$options = [
    'http' => [
        'method' => $method,
        'header' => implode("\r\n", $headers),
        'ignore_errors' => true,
        'timeout' => $timeout,
    ],
];

if ($method === 'POST') {
    $body = file_get_contents('php://input');
    if ($body === false) {
        http_response_code(400);
        echo json_encode(['error' => 'Nao foi possivel ler a solicitacao.'], JSON_UNESCAPED_UNICODE);
        exit;
    }
    $options['http']['content'] = $body;
}

$context = stream_context_create($options);
if ($path === '/api/chat/stream') {
    $stream = @fopen($url, 'r', false, $context);
    if ($stream === false) {
        http_response_code(503);
        echo json_encode([
            'error' => 'O motor da TIZIA nao esta respondendo.',
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }

    $status = 200;
    $responseContentType = '';
    if (isset($http_response_header) && is_array($http_response_header)) {
        foreach ($http_response_header as $headerLine) {
            if (preg_match('/^HTTP\/\S+\s+(\d{3})\b/', $headerLine, $matches)) {
                $status = (int) $matches[1];
            }
            if (preg_match('/^Content-Type:\s*([^;]+)/i', $headerLine, $matches)) {
                $responseContentType = strtolower(trim($matches[1]));
            }
        }
    }

    if ($status < 200 || $status >= 300 || $responseContentType !== 'text/event-stream') {
        $response = stream_get_contents($stream);
        fclose($stream);
        http_response_code($status);
        if ($responseContentType !== '') {
            header('Content-Type: ' . $responseContentType . '; charset=utf-8', true);
        }
        echo $response === false ? '' : $response;
        exit;
    }

    header('Content-Type: text/event-stream; charset=utf-8', true);
    header('Cache-Control: no-cache, no-transform', true);
    header('X-Accel-Buffering: no', true);
    ini_set('zlib.output_compression', '0');
    while (ob_get_level() > 0) {
        ob_end_flush();
    }
    flush();
    while (!feof($stream)) {
        $chunk = fread($stream, 4096);
        if ($chunk === false || $chunk === '') {
            break;
        }
        echo $chunk;
        flush();
    }
    fclose($stream);
    exit;
}

if (
    $method === 'GET'
    && preg_match('/^\/api\/video\/([a-f0-9]{32})$/', $path, $videoMatch)
) {
    $stream = @fopen($url, 'r', false, $context);
    if ($stream === false) {
        http_response_code(503);
        echo json_encode([
            'error' => 'O motor da TIZIA nao esta respondendo.',
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }

    $status = 200;
    if (isset($http_response_header) && is_array($http_response_header)) {
        foreach ($http_response_header as $headerLine) {
            if (preg_match('/^HTTP\/\S+\s+(\d{3})\b/', $headerLine, $matches)) {
                $status = (int) $matches[1];
            }
        }
    }
    if ($status < 200 || $status >= 300) {
        $response = stream_get_contents($stream);
        fclose($stream);
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8', true);
        echo $response === false ? '' : $response;
        exit;
    }

    http_response_code($status);
    header('Content-Type: video/mp4', true);
    header('Content-Disposition: attachment; filename="tizia-' . $videoMatch[1] . '.mp4"', true);
    header('Cache-Control: no-store', true);
    header('X-Accel-Buffering: no', true);
    ini_set('zlib.output_compression', '0');
    while (ob_get_level() > 0) {
        ob_end_flush();
    }
    flush();
    while (!feof($stream)) {
        $chunk = fread($stream, 1024 * 1024);
        if ($chunk === false || $chunk === '') {
            break;
        }
        echo $chunk;
        flush();
    }
    fclose($stream);
    exit;
}

$response = @file_get_contents($url, false, $context);
$status = 502;
$responseContentType = '';
if (isset($http_response_header) && is_array($http_response_header)) {
    foreach ($http_response_header as $header) {
        if (preg_match('/^HTTP\/\S+\s+(\d{3})\b/', $header, $matches)) {
            $status = (int) $matches[1];
        }
        if (preg_match('/^Content-Type:\s*([^;]+)/i', $header, $matches)) {
            $responseContentType = strtolower(trim($matches[1]));
        }
    }
}

if ($response === false) {
    http_response_code(503);
    echo json_encode([
        'error' => 'O motor da TIZIA nao esta respondendo.',
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

http_response_code($status);
if (in_array($responseContentType, ['audio/wav', 'video/mp4'], true)) {
    header('Content-Type: ' . $responseContentType, true);
}
echo $response;
