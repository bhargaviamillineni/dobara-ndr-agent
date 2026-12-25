FROM python:3.12-slim
WORKDIR /srv
COPY app ./app
RUN useradd --system dobara && mkdir /data && chown dobara /data
USER dobara
ENV DB_PATH=/data/dobara.db PORT=8000
EXPOSE 8000
CMD ["python", "-m", "app.server"]
