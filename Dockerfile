# Base image: Python 3.9 (Stable Bullseye release)
FROM python:3.9-slim-bullseye

# Environment variables to optimize Python execution
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory
WORKDIR /app

# Install system dependencies (Java is required for PySpark)
RUN apt-get update && apt-get install -y --no-install-recommends --fix-missing \
    build-essential \
    default-jre \
    procps \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements file
COPY requirements.txt .

# Install Python libraries
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir elasticsearch polars pandas google-api-python-client python-dotenv pyspark jupyterlab

# Expose Jupyter port
EXPOSE 8888

# Start Jupyter Lab
CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--allow-root", "--NotebookApp.token=''"]