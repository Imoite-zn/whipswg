import pytest

from recon import car_sizes


@pytest.mark.parametrize("make,model,year,name", [
    ("bmw", "M3 Competition", 2023, "BMW M3"), ("Nissan", "GTR", 2020, "Nissan GT-R"), ("Toyota", "Supra MK4", 1998, "Toyota Supra"),
    ("BMW", "X70", 2024, None), ("BMW", "X7", 2010, None), ("Lada", "Niva", 2000, None), ("BMW", "", 2024, None)])
def test_finding_the_real_size(make, model, year, name):
    found = car_sizes.find(make, model, year)
    assert (found and found.name) == name


def test_the_size_list_is_sane():
    for r in car_sizes._table():
        assert 2500 < int(r["length_mm"]) < 7000 and 1300 < int(r["width_mm"]) < 2300 and 900 < int(r["height_mm"]) < 2500
        assert int(r["year_from"]) <= int(r["year_to"]) and r["source"]


def test_a_badly_made_model_is_reported():
    x7 = car_sizes.find("BMW", "X7", 2024)
    assert car_sizes.problems((2.27, 1.84, 5.18), x7) == []  # mirrors are allowed for
    assert "1.40 m high" in car_sizes.problems((2.27, 1.40, 5.18), x7)[0]
