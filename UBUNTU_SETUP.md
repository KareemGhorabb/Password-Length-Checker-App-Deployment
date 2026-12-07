# Running SecureCheck on Ubuntu

This guide covers the steps to set up and run **SecureCheck** on an Ubuntu machine starting from a downloaded ZIP archive.

---

## 1. Download & Extract the Project

1. Download the repository as a `.zip` file.
2. Extract it and move into the project directory:

```bash
sudo apt update
sudo apt install -y unzip
unzip Password-Length-Checker-App-Deployment-main.zip
cd Password-Length-Checker-App-Deployment-main
```

---

## 2. Install System Dependencies (Python 3 & MySQL)

Install Python 3, `venv`, `pip`, and MySQL Server, then start and enable the MySQL service:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip mysql-server
sudo systemctl enable --now mysql
```

---

## 3. Configure the MySQL Database

1. Import the database schema:

```bash
sudo mysql < database/schema.sql
```

2. Create the application database user and grant privileges:

```bash
sudo mysql -e "CREATE USER IF NOT EXISTS 'securecheck_user'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
sudo mysql -e "CREATE USER IF NOT EXISTS 'securecheck_user'@'127.0.0.1' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
sudo mysql -e "GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'localhost';"
sudo mysql -e "GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'127.0.0.1';"
sudo mysql -e "FLUSH PRIVILEGES;"
```

*(Replace `YOUR_STRONG_PASSWORD` with a strong password of your choice.)*

---

## 4. Configure Environment Variables

Copy `.env.example` to `.env` and update the database password (and `APP_HOST` if you want to access the app from other machines on your network):

```bash
cp .env.example .env
sed -i 's/DB_PASSWORD=.*/DB_PASSWORD=YOUR_STRONG_PASSWORD/' .env
sed -i 's/APP_HOST=.*/APP_HOST=0.0.0.0/' .env
```

---

## 5. Install Python Dependencies

Create a virtual environment and install the backend requirements:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

---

## 6. Run the Application

### Foreground (for testing)
```bash
source .venv/bin/activate
python3 backend/app.py
```

### Background (keeps running after closing SSH)
```bash
nohup .venv/bin/python backend/app.py > app.log 2>&1 < /dev/null &
```

To stop the background process later:
```bash
pkill -f "backend/app.py"
```

---

## 7. Verify & Access

Check that the backend and database are healthy:
```bash
curl http://127.0.0.1:5000/api/health
```

Open the app in your browser:
- Locally on Ubuntu: `http://127.0.0.1:5000`
- From another machine on the same network: `http://<UBUNTU_IP>:5000`
