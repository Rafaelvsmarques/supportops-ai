FROM python:3.12-slim
WORKDIR /app
COPY supportops.py /app/
COPY static/ /app/static/
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app:app /data
USER app
EXPOSE 8080
ENTRYPOINT ["python", "supportops.py", "--host", "0.0.0.0", "--database", "/data/supportops.db"]
CMD ["--demo"]
