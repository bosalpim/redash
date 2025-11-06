#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
사용자를 성별과 나이별로 카운트하는 예제 스크립트

이 스크립트는 조직의 사용자 중 45세 이상의 남성과 여성을 각각 카운트합니다.

사용 방법:
    python examples/count_users_by_gender_age.py

요구사항:
    - User 테이블의 details 컬럼에 birth_date와 gender 정보가 있어야 합니다
    - birth_date: 'YYYY-MM-DD' 형식의 날짜
    - gender: 'male', 'female', 'other' 등의 문자열
"""

from datetime import date
from redash.models import User, Organization, db


def add_sample_users(org):
    """테스트용 샘플 사용자 추가"""
    print("샘플 사용자 추가 중...")

    sample_users = [
        {
            'name': '홍길동',
            'email': 'hong@example.com',
            'birth_date': date(1970, 5, 15),  # 55세
            'gender': 'male'
        },
        {
            'name': '김영희',
            'email': 'kim@example.com',
            'birth_date': date(1975, 8, 20),  # 50세
            'gender': 'female'
        },
        {
            'name': '이철수',
            'email': 'lee@example.com',
            'birth_date': date(1978, 3, 10),  # 47세
            'gender': 'male'
        },
        {
            'name': '박민수',
            'email': 'park@example.com',
            'birth_date': date(1995, 12, 25),  # 29세 (제외됨)
            'gender': 'male'
        },
        {
            'name': '최지영',
            'email': 'choi@example.com',
            'birth_date': date(1980, 1, 5),  # 45세
            'gender': 'female'
        },
    ]

    for user_data in sample_users:
        # 이미 존재하는 사용자인지 확인
        existing = User.query.filter(
            User.email == user_data['email'],
            User.org == org
        ).first()

        if not existing:
            user = User(
                name=user_data['name'],
                email=user_data['email'],
                org=org
            )
            user.birth_date = user_data['birth_date']
            user.gender = user_data['gender']
            db.session.add(user)
            print(f"  - {user_data['name']} ({user_data['gender']}, {user_data['birth_date'].year}년생) 추가됨")
        else:
            print(f"  - {user_data['name']} 이미 존재함")

    db.session.commit()
    print("샘플 사용자 추가 완료!\n")


def count_users_by_gender_and_age_example():
    """45세 이상 사용자를 성별로 카운트하는 예제"""

    # 첫 번째 조직 가져오기
    org = Organization.query.first()

    if not org:
        print("조직이 없습니다. 먼저 조직을 생성해주세요.")
        return

    print(f"조직: {org.name}")
    print("=" * 60)

    # 샘플 사용자 추가 (선택사항)
    # add_sample_users(org)

    # 방법 1: 클래스 메서드 사용
    print("\n[방법 1] User.count_by_gender_and_age() 메서드 사용")
    print("-" * 60)
    result = User.count_by_gender_and_age(org, min_age=45)

    print(f"\n45세 이상 사용자 카운트:")
    print(f"  남성 (male):   {result.get('male', 0)}명")
    print(f"  여성 (female): {result.get('female', 0)}명")
    print(f"  기타 (other):  {result.get('other', 0)}명")
    print(f"  미분류:        {result.get('unknown', 0)}명")
    print(f"\n  총합:          {sum(result.values())}명")

    # 방법 2: 직접 SQL 쿼리 사용
    print("\n\n[방법 2] 직접 SQL 쿼리 사용")
    print("-" * 60)

    from sqlalchemy import text

    sql_query = """
    SELECT
        COALESCE(details->>'gender', 'unknown') as gender,
        COUNT(*) as count
    FROM users
    WHERE
        org_id = :org_id
        AND disabled_at IS NULL
        AND (details->>'birth_date')::DATE <= :max_birth_date
    GROUP BY details->>'gender'
    ORDER BY count DESC
    """

    today = date.today()
    max_birth_date = date(today.year - 45, today.month, today.day)

    results = db.session.execute(
        text(sql_query),
        {'org_id': org.id, 'max_birth_date': max_birth_date}
    )

    print(f"\n45세 이상 사용자 카운트 (SQL 쿼리 결과):")
    total = 0
    for row in results:
        print(f"  {row.gender:15s}: {row.count}명")
        total += row.count
    print(f"\n  총합:          {total}명")

    # 방법 3: ORM을 사용한 상세 조회
    print("\n\n[방법 3] ORM으로 개별 사용자 조회")
    print("-" * 60)

    from sqlalchemy import cast

    users_45_plus = User.query.filter(
        User.org == org,
        User.disabled_at.is_(None),
        cast(User.details['birth_date'].astext, db.Date) <= max_birth_date
    ).order_by(User.birth_date).all()

    print(f"\n45세 이상 사용자 목록 ({len(users_45_plus)}명):")

    male_users = [u for u in users_45_plus if u.gender == 'male']
    female_users = [u for u in users_45_plus if u.gender == 'female']
    other_users = [u for u in users_45_plus if u.gender not in ['male', 'female', None]]
    unknown_users = [u for u in users_45_plus if u.gender is None]

    if male_users:
        print("\n  [남성]")
        for user in male_users:
            print(f"    - {user.name} ({user.email}): {user.age}세")

    if female_users:
        print("\n  [여성]")
        for user in female_users:
            print(f"    - {user.name} ({user.email}): {user.age}세")

    if other_users:
        print("\n  [기타]")
        for user in other_users:
            print(f"    - {user.name} ({user.email}): {user.age}세")

    if unknown_users:
        print("\n  [성별 미입력]")
        for user in unknown_users:
            print(f"    - {user.name} ({user.email}): {user.age}세")


if __name__ == '__main__':
    count_users_by_gender_and_age_example()
