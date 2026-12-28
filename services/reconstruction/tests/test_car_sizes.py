import pytest

from recon import car_sizes


@pytest.mark.parametrize("make,model,year,length", [
    ("bmw", "M3 Competition", 2023, 4.794), ("Nissan", "GTR", 2020, 4.71), ("Toyota", "Supra MK4", 1998, 4.52),
    ("Toyota", "Supra", 2021, 4.38), ("Mercedes", "C-Class", 2019, 4.70), ("Lexus", "RX350 F Sport", 2020, 4.89),
    ("Honda", "Civic sedan", 2019, 4.63), ("Mercedes", "G63", 2021, 4.62), ("Mazda", "3 sedan", 2020, 4.66), ("Honda", "Civic Type R", 2019, 4.52)])
def test_the_way_people_type_it(make, model, year, length):
    assert car_sizes.find(make, model, year).length == pytest.approx(length, abs=.03)


@pytest.mark.parametrize("make,model,year", [
    ("BMW", "X70", 2024), ("BMW", "X7", 2010), ("Lada", "Niva", 2000), ("BMW", "", 2024), ("BMW", "X7", None),
    ("Ford", "F-150", 2021), ("Honda", "Civic", 2019)])
def test_no_answer_when_unsure(make, model, year):
    assert car_sizes.find(make, model, year) is None


def test_the_person_is_told_what_would_help():
    assert "different sizes" in car_sizes.advice("Honda", "Civic", 2019) and "Hatch" in car_sizes.advice("Honda", "Civic", 2019)
    assert "do not know the real size" in car_sizes.advice("Lada", "Niva", 2000)


def test_the_size_list_is_sane():
    rows = [r for made in car_sizes._table().values() for _, r in made]
    assert len(rows) > 3000
    for r in rows:
        assert 2500 < int(r["length_mm"]) < 7000 and 1300 < int(r["width_mm"]) < 2300 and 900 < int(r["height_mm"]) < 2500
        assert int(r["year_from"]) <= int(r["year_to"]) and r["source"]


def test_a_badly_made_model_is_reported():
    x7 = car_sizes.find("BMW", "X7", 2024)
    assert car_sizes.problems((2.27, 1.84, 5.18), x7) == []  # mirrors are allowed for
    assert "1.40 m high" in car_sizes.problems((2.27, 1.40, 5.18), x7)[0]
