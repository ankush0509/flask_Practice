import pytest
from app import app, mongo
from bson.objectid import ObjectId

@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["MONGO_URI"] = "mongodb://localhost:27017/test_student_db"  # test DB
    client = app.test_client()

    # Setup: clear and create test data
    with app.app_context():
        mongo.db.students.delete_many({})
        mongo.db.students.insert_one({
            "_id": ObjectId("66fddff25f4b5f6a0a123456"),
            "name": "Test Student",
            "email": "test@student.com",
            "course": "Flask"
        })
    yield client

    # Teardown: drop DB after test
    with app.app_context():
        mongo.cx.drop_database("test_student_db")


def test_home_page(client):
    """Test if home page loads correctly"""
    response = client.get('/')
    assert response.status_code == 200
    assert b"Test Student" in response.data


def test_add_student(client):
    """Test adding a new student"""
    data = {"name": "New User", "email": "new@user.com", "course": "Python"}
    response = client.post('/add', data=data, follow_redirects=True)
    assert response.status_code == 200
    assert b"New User" in response.data


def test_update_student(client):
    """Test updating a student"""
    student_id = "66fddff25f4b5f6a0a123456"
    data = {"name": "Updated Name", "email": "updated@student.com", "course": "Updated Course"}
    response = client.post(f'/update/{student_id}', data=data, follow_redirects=True)
    assert response.status_code == 200
    assert b"Updated Name" in response.data


def test_delete_student(client):
    """Test deleting a student"""
    # Add a temporary student
    with app.app_context():
        student_id = mongo.db.students.insert_one({
            "name": "Temp User",
            "email": "temp@user.com",
            "course": "Temp Course"
        }).inserted_id

    response = client.get(f'/delete/{student_id}', follow_redirects=True)
    assert response.status_code == 200
    assert b"Temp User" not in response.data

# Test successful health check
def test_health_success(client):
    response = client.get('/health')
    assert response.status_code == 200
    assert response.get_json()['status'] == 'healthy'


# Test application when MongoDB fails
def test_health_failure(client):
    from unittest.mock import patch

    with patch('app.mongo') as mock_mongo:
        mock_mongo.cx.admin.command.side_effect = Exception(
            "Database connection failed"
        )
        response = client.get('/health')
        assert response.status_code == 503
        assert response.get_json()['status'] == 'unhealthy'


# Test student registration with missing email
def test_add_student_missing_email(client):
    data = {
        "name": "Test Student",
        "course": "DevOps"
    }
    response = client.post('/add', data=data)
    assert response.status_code == 400
# Intentional failure for CI/CD assignment verification
def test_intentional_failure():
    assert False, "Intentional failure to verify CI/CD pipeline"