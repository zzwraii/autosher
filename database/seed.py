"""
Слой данных (Data): создание таблиц и начальное заполнение автопарка.
Data layer: table creation and initial fleet seeding.

data/cars.json — только источник для первого заполнения. После этого единым источником
правды о машинах является таблица cars (её отдаёт GET /api/cars).
data/cars.json is only the source for the first fill. After that the single source
of truth about cars is the cars table (served by GET /api/cars).
"""
import json

from .models import db, Car


def seed_cars(seed_path):
    """
    Заполнить таблицу cars из JSON-файла, если она пуста.
    Fill the cars table from a JSON file if it is empty.

    :param seed_path: путь к data/cars.json / path to data/cars.json
    :return: число добавленных машин / number of cars added
    """
    if Car.query.first() is not None:
        return 0
    with open(seed_path, 'r', encoding='utf-8') as seed_file:
        payload = json.load(seed_file)
    for item in payload['cars']:
        db.session.add(Car(
            name=item['name'],
            class_key=item['classKey'],
            class_label=item['class'],
            badge_class=item['badgeClass'],
            badge_label=item['badgeLabel'],
            card_badge_class=item.get('cardBadgeClass', item['classKey']),
            emoji=item['emoji'],
            image=item['image'],
            year=item.get('year'),
            engine=item.get('engine'),
            transmission=item.get('transmission'),
            short_transmission=item.get('shortTransmission'),
            fuel=item.get('fuel'),
            short_fuel=item.get('shortFuel'),
            seats=item.get('seats', 5),
            consumption=item.get('consumption'),
            trunk=item.get('trunk'),
            acceleration=item.get('acceleration'),
            price_per_min=item['pricePerMin'],
            price_hour=item['priceHour'],
            price_day=item['priceDay'],
            features=item.get('features', []),
            locations=item.get('locations', []),
        ))
    db.session.commit()
    return len(payload['cars'])


def init_database(app):
    """
    Создать все таблицы (если их нет) и засеять автопарк.
    Create all tables (if missing) and seed the fleet.

    :param app: экземпляр Flask / Flask instance
    """
    with app.app_context():
        db.create_all()
        seed_cars(app.config['CARS_SEED_FILE'])
