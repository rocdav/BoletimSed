FROM python:3.9-slim

# Instalar dependências do sistema
RUN apt-get update && apt-get install -y \
    ghostscript \
    python3-opencv \
    libgl1-mesa-glx \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Criar diretórios necessários e definir permissões
RUN mkdir -p /root/.config/matplotlib && \
    mkdir -p /root/.cache/matplotlib && \
    chmod -R 777 /root/.config/matplotlib && \
    chmod -R 777 /root/.cache/matplotlib

# Configurar diretório de trabalho
WORKDIR /code

# Copiar requirements e instalar dependências Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar o código da aplicação
COPY app.py .

# Configurar variável de ambiente para o matplotlib
ENV MPLCONFIGDIR=/tmp/matplotlib

# Comando para iniciar a aplicação
CMD ["python", "app.py"]