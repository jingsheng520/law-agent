FROM python:3.11-slim

WORKDIR /app

# 本项目零第三方依赖，不需要 pip install
COPY server.py retriever.py ./
COPY data ./data
COPY static ./static

# 密钥通过平台环境变量注入，不要写进镜像
ENV PORT=8000
EXPOSE 8000

CMD ["python", "server.py"]
