<?php
/**
 * 和 index.html 放在同一目录。
 * 浏览器不能把商店图直接传到 Google /upload，由本文件在服务器上代发。
 * 只允许转发到 www.googleapis.com/upload/androidpublisher/v3/
 */
header("Cache-Control: no-store");
header("X-GP-Proxy: 1");

if ($_SERVER["REQUEST_METHOD"] === "GET") {
  http_response_code(204);
  exit;
}

if ($_SERVER["REQUEST_METHOD"] !== "POST") {
  http_response_code(405);
  header("Content-Type: text/plain; charset=utf-8");
  echo "只接受 POST 上传";
  exit;
}

$path = isset($_GET["path"]) ? (string) $_GET["path"] : "";
$path = ltrim($path, "/");
$ok = preg_match(
  '#^androidpublisher/v3/applications/[A-Za-z0-9._]+/edits/[A-Za-z0-9._-]+/(listings/[A-Za-z0-9._-]+/[A-Za-z]+|bundles)(\?uploadType=media)?$#',
  $path
);
if (!$ok) {
  http_response_code(400);
  header("Content-Type: text/plain; charset=utf-8");
  echo "拒绝转发：path 不在允许范围内";
  exit;
}

$url = "https://www.googleapis.com/upload/" . $path;
$auth = "";
if (!empty($_SERVER["HTTP_AUTHORIZATION"])) {
  $auth = $_SERVER["HTTP_AUTHORIZATION"];
} elseif (function_exists("apache_request_headers")) {
  $headers = apache_request_headers();
  foreach ($headers as $k => $v) {
    if (strtolower($k) === "authorization") {
      $auth = $v;
      break;
    }
  }
}
if ($auth === "") {
  http_response_code(401);
  header("Content-Type: text/plain; charset=utf-8");
  echo "缺少 Authorization";
  exit;
}

$body = file_get_contents("php://input");
$contentType = isset($_SERVER["CONTENT_TYPE"]) ? $_SERVER["CONTENT_TYPE"] : "application/octet-stream";

if (!function_exists("curl_init")) {
  http_response_code(500);
  header("Content-Type: text/plain; charset=utf-8");
  echo "服务器未启用 PHP curl，无法转发 Google 上传";
  exit;
}

$ch = curl_init($url);
curl_setopt($ch, CURLOPT_POST, true);
curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
curl_setopt($ch, CURLOPT_HEADER, false);
curl_setopt($ch, CURLOPT_TIMEOUT, 300);
curl_setopt($ch, CURLOPT_HTTPHEADER, array(
  "Authorization: " . $auth,
  "Content-Type: " . $contentType,
));
$response = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
$respType = curl_getinfo($ch, CURLINFO_CONTENT_TYPE);
$err = curl_error($ch);
curl_close($ch);

if ($response === false) {
  http_response_code(502);
  header("Content-Type: text/plain; charset=utf-8");
  echo "转发 Google /upload 失败: " . $err;
  exit;
}

http_response_code($status ? $status : 502);
if ($respType) {
  header("Content-Type: " . $respType);
} else {
  header("Content-Type: application/json");
}
echo $response;
