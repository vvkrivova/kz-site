<?php
/* =========================================================
   Tian Way — занятость автодомов из «Онлайн-записи» Битрикс24 для страницы аренды.
   GET /api/availability[?vehicle=forland-s1] — всегда период «сегодня — +400 дней» по Бишкеку (from/to в адресе
   не учитываются: иначе каждый новый период шел бы в Битрикс мимо кэша и тратил его лимит).
   Ответ: {"ok":true,"busy":{"forland-s1":[["2026-12-10","2026-12-17"]],…}} — только интервалы занятости,
   без названий записей, описаний и данных клиентов. Интервал — с дня выдачи до дня возврата.
   Ответ хранится 60 секунд (хостинг медленный, а Битрикс ограничивает частоту запросов).
   Битрикс не подключен — {"ok":false,"reason":"off"}: сайт берет даты из data/rent.json (панель).
   ========================================================= */

require __DIR__ . '/bitrix.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

function out($data, $code = 200)
{
    http_response_code($code);
    echo json_encode($data);
    exit;
}

if (!tw_configured()) {
    out(array('ok' => false, 'reason' => 'off'));
}

$from = date('Y-m-d');
$to = date('Y-m-d', time() + 400 * 86400);
$vehicle = isset($_GET['vehicle']) && is_string($_GET['vehicle']) ? $_GET['vehicle'] : '';
if ($vehicle !== '' && !isset(TW_CARS[$vehicle])) {
    out(array('ok' => false, 'reason' => 'vehicle'), 400);
}

// один кэш на всех (все машины, сегодняшний период) — 60 секунд, с блокировкой от stampede и атомарной записью
$cache = tw_tmp('busy-' . $from . '.json');
$cached = is_file($cache) ? json_decode((string) file_get_contents($cache), true) : null;
$fresh = is_array($cached) && is_file($cache) && filemtime($cache) > time() - 60;
$busy = $fresh ? $cached : null;
if (!is_array($busy)) {
    $lock = @fopen($cache . '.lock', 'c');
    $locked = $lock && flock($lock, is_array($cached) ? (LOCK_EX | LOCK_NB) : LOCK_EX);
    if (!$locked && is_array($cached)) {
        $busy = $cached; // другой запрос уже обновляет кэш — отдаем слегка устаревший вместо stampede
    } else {
        if (is_file($cache) && filemtime($cache) > time() - 60) {
            $busy = json_decode((string) file_get_contents($cache), true);
        }
        if (!is_array($busy)) {
            try {
                $busy = tw_busy($from, $to);
            } catch (TwBitrixError $e) {
                if ($locked) {
                    flock($lock, LOCK_UN);
                }
                if ($lock) {
                    fclose($lock);
                }
                error_log('Tian Way availability: ' . $e->getMessage());
                out(array('ok' => false, 'reason' => 'check'), 503);
            }
            $tmp = $cache . '.' . getmypid();
            if (@file_put_contents($tmp, json_encode($busy)) !== false) {
                @rename($tmp, $cache);
            }
        }
        if ($locked) {
            flock($lock, LOCK_UN);
        }
    }
    if ($lock) {
        fclose($lock);
    }
}
out(array('ok' => true, 'busy' => $vehicle !== '' ? array($vehicle => $busy[$vehicle]) : $busy));
