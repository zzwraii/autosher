"""
Базовые тесты REST API и расчёта стоимости (stdlib unittest, БД в памяти).
Basic tests for the REST API and cost calculation (stdlib unittest, in-memory DB).

Запуск / Run:  python -m unittest discover tests
"""
import os
import sys
import unittest
from datetime import timedelta

# Корень проекта в sys.path, чтобы импортировать app/config. / Project root on sys.path to import app/config.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app  # noqa: E402
from config import Config  # noqa: E402
from database import db, Booking  # noqa: E402
from services.ride_service import calculate_cost  # noqa: E402


class TestConfig(Config):
    """
    Настройки для тестов: SQLite в памяти.
    Test settings: in-memory SQLite.
    """
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite://'


class ApiTestCase(unittest.TestCase):
    """
    Сквозной сценарий: регистрация → бронь → поездка → итог.
    End-to-end scenario: sign-up → booking → ride → total.
    """

    def setUp(self):
        """Создать приложение и тестовый клиент. / Create the app and a test client."""
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

    def register(self, email='user@example.test', password='secret12'):
        """Зарегистрировать тестового пользователя. / Register a test user."""
        return self.client.post('/api/register', json={'name': 'Тест', 'email': email, 'password': password})

    def test_cars_come_from_db(self):
        """GET /api/cars отдаёт 11 моделей из БД. / GET /api/cars returns 11 models from the DB."""
        cars = self.client.get('/api/cars').get_json()['cars']
        self.assertEqual(len(cars), 11)
        self.assertEqual(sum(len(car['locations']) for car in cars), 15)

    def test_password_is_hashed_and_login_checks_it(self):
        """Пароль хранится хешем; неверный пароль → 401. / Password is stored hashed; wrong password → 401."""
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register().status_code, 409)
        with self.app.app_context():
            from database import User
            stored = User.query.first().password_hash
        self.assertNotIn('secret12', stored)
        self.assertEqual(self.client.post('/api/login', json={'email': 'user@example.test', 'password': 'wrong1'}).status_code, 401)
        self.assertEqual(self.client.post('/api/login', json={'email': 'USER@example.test', 'password': 'secret12'}).status_code, 200)

    def test_booking_requires_login(self):
        """Бронь без входа → 401. / Booking without login → 401."""
        response = self.client.post('/api/bookings', json={'carId': 1, 'tariff': 'minute', 'date': '2026-11-24T10:00'})
        self.assertEqual(response.status_code, 401)

    def test_ride_flow_server_side_cost(self):
        """Сервер считает стоимость по своим часам. / The server computes the cost by its own clock."""
        self.register()
        booking = self.client.post('/api/bookings', json={'carId': 1, 'tariff': 'minute', 'date': '2026-11-24T10:00'}).get_json()['booking']
        self.assertEqual(self.client.post('/api/rides/start', json={'bookingId': booking['id']}).status_code, 200)
        # Сдвинуть старт на 10 мин 30 с назад → оплачиваются 11 минут. / Move start 10 min 30 s back → 11 minutes billed.
        with self.app.app_context():
            row = db.session.get(Booking, booking['id'])
            row.started_at -= timedelta(minutes=10, seconds=30)
            db.session.commit()
        ride = self.client.post('/api/rides/finish', json={}).get_json()['ride']
        self.assertEqual(ride['status'], 'completed')
        self.assertEqual(ride['durationMinutes'], 11)
        self.assertEqual(ride['total'], 11 * 8)
        self.assertEqual(self.client.post('/api/rides/finish', json={}).status_code, 404)


class CostTestCase(unittest.TestCase):
    """
    Тарифы: поминутный, пакеты с доплатой сверх лимита.
    Tariffs: per-minute, packages with overage.
    """

    class FakeCar:
        """Машина с ценами Hyundai Solaris. / Car with Hyundai Solaris prices."""
        price_per_min, price_hour, price_day = 8, 390, 2100

    def test_costs(self):
        """Проверка всех трёх тарифов. / Check all three tariffs."""
        car = self.FakeCar()
        self.assertEqual(calculate_cost(car, 'minute', 30), 240)
        self.assertEqual(calculate_cost(car, 'hour', 100), 390)
        self.assertEqual(calculate_cost(car, 'hour', 130), 390 + 10 * 8)
        self.assertEqual(calculate_cost(car, 'day', 1440), 2100)


if __name__ == '__main__':
    unittest.main()
