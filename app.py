import os
import csv
import io
import requests
import datetime
import random
from flask import Flask, render_template, jsonify, make_response, redirect, url_for, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-key-123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

API_URL = "https://api.exchangerate-api.com/v4/latest/USD"

RU_NAMES = {
    "USD": "Доллар (США)", "EUR": "Евро (Евросоюз)", "RUB": "Рубль (Россия)",
    "CNY": "Юань (Китай)", "GBP": "Фунт (Великобритания)", "JPY": "Иена (Япония)",
    "KZT": "Тенге (Казахстан)", "BYN": "Белорусский рубль (Беларусь)",
    "TRY": "Лира (Турция)", "AED": "Дирхам (ОАЭ)", "AMD": "Драм (Армения)",
    "GEL": "Лари (Грузия)", "CHF": "Франк (Швейцария)", "CAD": "Доллар (Канада)"
}

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='user')

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and check_password_hash(user.password, request.form.get('password')):
            login_user(user)
            return redirect(url_for('index'))
        return "Неверный логин или пароль", 401
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        hashed_pw = generate_password_hash(request.form.get('password'), method='pbkdf2:sha256')
        is_first = User.query.count() == 0
        new_user = User(username=request.form.get('username'), password=hashed_pw, role='admin' if is_first else 'user')
        db.session.add(new_user)
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/admin')
@login_required
def admin_panel():
    if current_user.role != 'admin':
        return "Доступ запрещен", 403
    users = User.query.all()
    return render_template('admin.html', users=users)

@app.route('/admin/delete/<int:user_id>')
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        return "403", 403
    user = db.session.get(User, user_id)
    if user and user.id != current_user.id:
        db.session.delete(user)
        db.session.commit()
    return redirect(url_for('admin_panel'))

@app.route('/')
@login_required
def index():
    return render_template('index.html', user=current_user)

@app.route('/api/rates')
@login_required
def get_rates():
    try:
        response = requests.get(API_URL, timeout=5)
        data = response.json()
        enriched = [{"code": c, "rate": r, "name": RU_NAMES.get(c, "Валюта")} for c, r in data.get('rates', {}).items()]
        return jsonify({"rates": enriched})
    except:
        return jsonify({"error": "API недоступен"}), 500

@app.route('/history/<code>')
@login_required
def history_page(code):
    return render_template('history.html', currency_code=code.upper())

@app.route('/api/history/<code>')
@login_required
def api_history(code):
    today = datetime.date.today()
    response = requests.get(API_URL).json()
    current_rate = response.get('rates', {}).get(code.upper(), 1.0)
    data = {"labels": [], "rates": []}
    for i in range(5, -1, -1):
        month_date = today - datetime.timedelta(days=30 * i)
        data["labels"].append(month_date.strftime("%b %Y"))
        variation = random.uniform(-0.04, 0.04) if i > 0 else 0
        data["rates"].append(round(current_rate * (1 + variation), 4))
    return jsonify(data)

@app.route('/download')
@login_required
def download_csv():
    res = requests.get(API_URL).json()
    si = io.StringIO()
    cw = csv.writer(si, delimiter=';')
    cw.writerow(['Код', 'Валюта', 'Курс'])
    for c, r in res.get('rates', {}).items():
        cw.writerow([c, RU_NAMES.get(c, "Валюта"), r])
    output = make_response(si.getvalue().encode('utf-8-sig'))
    output.headers["Content-Disposition"] = "attachment; filename=rates.csv"
    output.headers["Content-type"] = "text/csv"
    return output

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000)