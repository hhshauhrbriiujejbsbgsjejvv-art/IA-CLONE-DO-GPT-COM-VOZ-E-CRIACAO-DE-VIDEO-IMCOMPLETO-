<?php
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
$file = __DIR__ . $path;

if ($path === '/' || $path === '/index.html') {
    return false;
}

if (str_starts_with($path, '/api/')) {
    require __DIR__ . '/api.php';
    return true;
}

if (is_file($file)) {
    return false;
}

http_response_code(404);
header('Content-Type: text/plain; charset=utf-8');
echo 'Not found';
