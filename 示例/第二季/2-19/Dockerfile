# 2-19 Dockerfile 草案（环境前提：本机未安装 Docker，未执行 docker build）
# 选用 osgeo/gdal 官方镜像自带 GDAL Python 绑定，避免 slim 镜像里编译 GDAL。
FROM osgeo/gdal:ubuntu-small-3.13.0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# 数据不烤进镜像：由 compose 以只读卷挂载到 /app/data，并通过 DATA_DIR 指向它
ENV DATA_DIR=/app/data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
