# syntax=docker/dockerfile:1
FROM nginx:1.27-alpine

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY static/index.html /usr/share/nginx/html/index.html

EXPOSE 80
