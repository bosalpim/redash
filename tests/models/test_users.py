from tests import BaseTestCase, authenticated_user

from redash import redis_connection
from redash.models import User, db
from redash.utils import dt_from_timestamp
from redash.models.users import (
    sync_last_active_at,
    update_user_active_at,
    LAST_ACTIVE_KEY,
)
from datetime import date


class TestUserUpdateGroupAssignments(BaseTestCase):
    def test_default_group_always_added(self):
        user = self.factory.create_user()

        user.update_group_assignments(["g_unknown"])
        db.session.refresh(user)

        self.assertCountEqual([user.org.default_group.id], user.group_ids)

    def test_update_group_assignments(self):
        user = self.factory.user
        new_group = self.factory.create_group(name="g1")

        user.update_group_assignments(["g1"])
        db.session.refresh(user)

        self.assertCountEqual([user.org.default_group.id, new_group.id], user.group_ids)


class TestUserFindByEmail(BaseTestCase):
    def test_finds_users(self):
        user = self.factory.create_user(email="test@example.com")
        user2 = self.factory.create_user(
            email="test@example.com", org=self.factory.create_org()
        )

        users = User.find_by_email(user.email)
        self.assertIn(user, users)
        self.assertIn(user2, users)

    def test_finds_users_case_insensitive(self):
        user = self.factory.create_user(email="test@example.com")

        users = User.find_by_email("test@EXAMPLE.com")
        self.assertIn(user, users)


class TestUserGetByEmailAndOrg(BaseTestCase):
    def test_get_user_by_email_and_org(self):
        user = self.factory.create_user(email="test@example.com")

        found_user = User.get_by_email_and_org(user.email, user.org)
        self.assertEqual(user, found_user)

    def test_get_user_by_email_and_org_case_insensitive(self):
        user = self.factory.create_user(email="test@example.com")

        found_user = User.get_by_email_and_org("TEST@example.com", user.org)
        self.assertEqual(user, found_user)


class TestUserSearch(BaseTestCase):
    def test_non_unicode_search_string(self):
        user = self.factory.create_user(name="אריק")

        assert user in User.search(User.all(user.org), term="א")


class TestUserRegenerateApiKey(BaseTestCase):
    def test_regenerate_api_key(self):
        user = self.factory.user
        before_api_key = user.api_key
        user.regenerate_api_key()

        # check committed by research
        user = User.query.get(user.id)
        self.assertNotEqual(user.api_key, before_api_key)


class TestUserDetail(BaseTestCase):
    # def setUp(self):
    #     super(TestUserDetail, self).setUp()
    #     # redis_connection.flushdb()

    def test_userdetail_db_default(self):
        with authenticated_user(self.client) as user:
            self.assertEqual(user.details, {})
            self.assertIsNone(user.active_at)

    def test_userdetail_db_default_save(self):
        with authenticated_user(self.client) as user:
            user.details["test"] = 1
            db.session.commit()

            user_reloaded = User.query.filter_by(id=user.id).first()
            self.assertEqual(user.details["test"], 1)
            self.assertEqual(
                user_reloaded,
                User.query.filter(
                    User.details["test"].astext.cast(db.Integer) == 1
                ).first(),
            )

    def test_sync(self):
        with authenticated_user(self.client) as user:
            rv = self.client.get("/default/")
            timestamp = dt_from_timestamp(
                redis_connection.hget(LAST_ACTIVE_KEY, user.id)
            )
            sync_last_active_at()

            user_reloaded = User.query.filter(User.id == user.id).first()
            self.assertIn("active_at", user_reloaded.details)
            self.assertEqual(user_reloaded.active_at, timestamp)


class TestUserGenderAndAge(BaseTestCase):
    def test_user_age_calculation(self):
        """Test that age is calculated correctly from birth_date"""
        user = self.factory.create_user()

        # Set birth date to 30 years ago
        today = date.today()
        user.birth_date = date(today.year - 30, today.month, today.day)
        db.session.commit()

        self.assertEqual(user.age, 30)

    def test_user_age_none_when_no_birth_date(self):
        """Test that age is None when birth_date is not set"""
        user = self.factory.create_user()
        self.assertIsNone(user.age)

    def test_user_gender_storage(self):
        """Test that gender can be stored and retrieved"""
        user = self.factory.create_user()
        user.gender = 'male'
        db.session.commit()

        user_reloaded = User.query.filter(User.id == user.id).first()
        self.assertEqual(user_reloaded.gender, 'male')

    def test_count_by_gender_and_age(self):
        """Test counting users by gender for age 45+"""
        org = self.factory.org
        today = date.today()

        # Create test users with different ages and genders
        # User 1: 50-year-old male
        user1 = self.factory.create_user(email="male50@example.com")
        user1.birth_date = date(today.year - 50, 1, 1)
        user1.gender = 'male'

        # User 2: 48-year-old female
        user2 = self.factory.create_user(email="female48@example.com")
        user2.birth_date = date(today.year - 48, 1, 1)
        user2.gender = 'female'

        # User 3: 45-year-old male (exactly 45)
        user3 = self.factory.create_user(email="male45@example.com")
        user3.birth_date = date(today.year - 45, today.month, today.day)
        user3.gender = 'male'

        # User 4: 30-year-old female (should not be counted)
        user4 = self.factory.create_user(email="female30@example.com")
        user4.birth_date = date(today.year - 30, 1, 1)
        user4.gender = 'female'

        # User 5: 60-year-old with no gender specified
        user5 = self.factory.create_user(email="unknown60@example.com")
        user5.birth_date = date(today.year - 60, 1, 1)

        db.session.commit()

        # Test the count_by_gender_and_age method
        result = User.count_by_gender_and_age(org, min_age=45)

        # Should have 2 males (50 and 45 years old)
        self.assertEqual(result.get('male', 0), 2)

        # Should have 1 female (48 years old)
        self.assertEqual(result.get('female', 0), 1)

        # Should have 1 unknown gender (60 years old)
        self.assertEqual(result.get('unknown', 0), 1)

        # 30-year-old should not be counted
        # Total should be 4 (not including the 30-year-old)
        self.assertEqual(sum(result.values()), 4)

    def test_count_by_gender_excludes_disabled_users(self):
        """Test that disabled users are not counted"""
        org = self.factory.org
        today = date.today()

        # Create a 50-year-old male user
        user = self.factory.create_user(email="disabled@example.com")
        user.birth_date = date(today.year - 50, 1, 1)
        user.gender = 'male'
        db.session.commit()

        # Count before disabling
        result_before = User.count_by_gender_and_age(org, min_age=45)
        male_count_before = result_before.get('male', 0)

        # Disable the user
        user.disable()
        db.session.commit()

        # Count after disabling
        result_after = User.count_by_gender_and_age(org, min_age=45)
        male_count_after = result_after.get('male', 0)

        # Should have one less male user
        self.assertEqual(male_count_after, male_count_before - 1)

    def test_count_with_different_age_threshold(self):
        """Test counting with a different age threshold"""
        org = self.factory.org
        today = date.today()

        # Create users of various ages
        user1 = self.factory.create_user(email="user30@example.com")
        user1.birth_date = date(today.year - 30, 1, 1)
        user1.gender = 'male'

        user2 = self.factory.create_user(email="user40@example.com")
        user2.birth_date = date(today.year - 40, 1, 1)
        user2.gender = 'male'

        user3 = self.factory.create_user(email="user50@example.com")
        user3.birth_date = date(today.year - 50, 1, 1)
        user3.gender = 'male'

        db.session.commit()

        # Test with min_age=35 (should count 2 users: 40 and 50)
        result_35 = User.count_by_gender_and_age(org, min_age=35)
        self.assertEqual(result_35.get('male', 0), 2)

        # Test with min_age=45 (should count 1 user: 50)
        result_45 = User.count_by_gender_and_age(org, min_age=45)
        self.assertEqual(result_45.get('male', 0), 1)
