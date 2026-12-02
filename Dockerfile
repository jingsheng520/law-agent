FROM python:3.11-slim

WORKDIR /app

# 本项目零第三方依赖，不需要 pip install
COPY server.py retriever.py ./
COPY data ./data
COPY static ./static

# 构建时打印前端文件大小，可从日志确认拿到的是哪一版
RUN echo "=== static/index.html ===" && wc -c static/index.html

ENV PORT=8000
EXPOSE 8000

CMD ["python", "server.py"]
