import os

# Chạy trực tiếp "python run.py" = máy phát triển → cho phép khoá dev, cookie không cần https, bật debug.
# Production chạy bằng "gunicorn run:app" (không đi qua nhánh này) nên BẮT BUỘC có SECRET_KEY thật.
if __name__ == "__main__":
    os.environ.setdefault("APP_ENV", "development")

from app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    # debug=True chỉ dùng khi phát triển, KHÔNG bật khi deploy thật lên server
    app.run(debug=True, host="127.0.0.1", port=5000)
