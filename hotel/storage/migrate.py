"""Script chuyển dữ liệu từ ``data/*.json`` sang SQLite ``data/hotel.db``.

Có thể gọi trực tiếp trong code hoặc chạy từ dòng lệnh:
    python -m hotel.storage.migrate
"""

import argparse

from hotel.storage.sqlite_storage import migrate_json_to_sqlite


def main() -> None:
    parser = argparse.ArgumentParser(description="Chuyển dữ liệu JSON sang SQLite (hotel.db).")
    parser.add_argument("--data-dir", default="data", help="Thư mục chứa *.json (mặc định: data)")
    parser.add_argument("--db-path", default=None, help="Đường dẫn file SQLite đích")
    parser.add_argument("--force", action="store_true",
                        help="Ghi đè dữ liệu trong SQLite nếu đã tồn tại")
    args = parser.parse_args()

    messages = migrate_json_to_sqlite(args.data_dir, args.db_path, force=args.force)
    if messages:
        for msg in messages:
            print(msg)
    else:
        print("Không có dữ liệu JSON mới cần chuyển (DB đã có dữ liệu hoặc chưa có file JSON).")


if __name__ == "__main__":
    main()
