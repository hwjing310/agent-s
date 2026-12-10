FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY knowledge_docs ./knowledge_docs
CMD ["streamlit", "run", "ui.py", "--server.address", "0.0.0.0"]
