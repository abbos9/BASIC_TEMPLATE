FROM python:3.11

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 9000

# Команда у тебя уже задана в docker-compose (python manage.py runserver ...),
# поэтому CMD здесь можно не писать.
