FROM python:3.9-slim

# Instalar dependências do sistema
RUN apt-get update && apt-get install -y \
    ghostscript \
    python3-opencv \
    libgl1-mesa-glx \
    fonts-liberation \
    fontconfig \
    && rm -rf /var/lib/apt/lists/*

# Configurar diretórios e permissões para fontconfig e matplotlib
RUN mkdir -p /usr/share/fonts/truetype/liberation && \
    mkdir -p /root/.cache/matplotlib && \
    mkdir -p /root/.config/fontconfig && \
    chmod -R 777 /root/.cache/matplotlib && \
    chmod -R 777 /root/.config/fontconfig

# Configurar diretório de trabalho
WORKDIR /code

#