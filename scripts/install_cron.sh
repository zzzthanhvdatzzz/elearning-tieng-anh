#!/usr/bin/env bash
# scripts/install_cron.sh — cài lịch chạy tự động cho job email tuần và sao lưu CSDL.
#
# Dùng:      bash scripts/install_cron.sh          (cài)
#            bash scripts/install_cron.sh --remove (gỡ)
#
# Ghi chú: cron KHÔNG chạy khi máy tắt/ngủ. Với laptop, nên dùng launchd (macOS) hoặc
# systemd timer (Linux) — script này in hướng dẫn ở cuối.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! command -v crontab >/dev/null 2>&1; then
  echo "Không tìm thấy crontab trên máy này." >&2
  exit 1
fi

PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
LOG_DIR="$ROOT/data/logs"

TAG="# elearning-nhom05"
existing="$( (crontab -l 2>/dev/null || true) | awk -v root="$ROOT" -v tag="$TAG" '
  index($0, tag) { next }
  index($0, " cd " root " && ") &&
    ($0 ~ / -m app\.jobs\.weekly_email( --reminders)? >> / ||
     $0 ~ / scripts\/backup_db\.py --keep 14 >> /) { next }
  { print }
')"
if [ "${1:-}" = "--remove" ]; then
  printf '%s\n' "$existing" | crontab -
  echo "Đã gỡ lịch tự động của elearning-nhom05."
  exit 0
fi

mkdir -p "$LOG_DIR"
printf -v root_q '%q' "$ROOT"
printf -v python_q '%q' "$PY"
printf -v logs_q '%q' "$LOG_DIR"
{
  printf '%s\n' "$existing"
  printf '0 * * * * cd %s && %s -m app.jobs.weekly_email >> %s/weekly-email.log 2>&1 %s weekly-email\n' "$root_q" "$python_q" "$logs_q" "$TAG"
  printf '0 * * * * cd %s && %s -m app.jobs.weekly_email --reminders >> %s/reminders.log 2>&1 %s deadline-reminders\n' "$root_q" "$python_q" "$logs_q" "$TAG"
  printf '30 2 * * * cd %s && %s scripts/backup_db.py --keep 14 >> %s/backup.log 2>&1 %s backup-db\n' "$root_q" "$python_q" "$logs_q" "$TAG"
} | sed '/^$/d' | crontab -

echo "Đã cài 3 lịch:"
echo "  • Hằng giờ — kiểm tra báo cáo tuần đến hạn từ 07:00 thứ Hai (giờ Việt Nam), thử gửi lại thư lỗi và dọn audio cũ"
echo "  • Hằng giờ (phút 00) — nhắc hạn nộp bài trước 24 giờ"
echo "  • Hằng ngày 02:30 — sao lưu CSDL, giữ 14 bản gần nhất"
echo "Log: $LOG_DIR/"
echo
echo "Kiểm tra lịch:  crontab -l | grep elearning"
echo
echo "LƯU Ý: cron không chạy khi máy tắt hoặc ngủ."
echo "  macOS (launchd):  xem docs/CAP_NHAT_KIEN_TRUC.md mục 'Chạy tự động'"
echo "  Linux (systemd): dùng timer thay cron nếu là máy chủ thật."
echo
