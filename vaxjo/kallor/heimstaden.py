"""Heimstaden: JSON från sajtens egen sökfunktion (admin-ajax)."""
from __future__ import annotations

from urllib.parse import quote

from ..modell import annons, delad, heltal, iso_datum, ort_och_omrade, rum, stor_bokstav, tal

SOK = (
    "https://heimstaden.com/se/wp-admin/admin-ajax.php?action=hose_search&query_string="
)


def tolka(svar: dict, kalla: dict, typ: str = "bostad") -> list[dict]:
    ut = []
    for o in svar.get("objects", []):
        _, omrade = ort_och_omrade(o.get("area_name"))
        ut.append(annons(
            id=f"{kalla['id']}:{o['rental_object_id']}", kalla=kalla["id"], hyresvard=kalla["hyresvard"],
            typ="student" if o.get("show_student_badge") else typ,
            adress=o.get("street_address"), omrade=omrade, ort=stor_bokstav(o.get("city")),
            lgh_nr=o.get("flat_number") or None,
            rum=rum(o.get("rooms")) or tal(o.get("rooms_value")),
            delad=delad(o.get("rooms")),
            yta=tal(o.get("size_main")), hyra=heltal(o.get("rental_cost")),
            inflytt=iso_datum(o.get("available_from_date")),
            url=o.get("permalink"),
            balkong=o.get("has_property_balcony") == "1" or None,
            uteplats=o.get("has_property_terrace") == "1" or None,
            lat=tal(o.get("latitude")), lon=tal(o.get("longitude")),
        ))
    return ut


def hamta(klient, kalla: dict, cache: dict, i_kommunen) -> list[dict]:
    """Två sökningar: vanliga lägenheter och studentbostäder (sajten skiljer på dem)."""
    bas = (
        f"text={kalla.get('sokord', 'Växjö')}&number_of_rooms_min=1&number_of_rooms_max=10"
        "&rent_min=0&rent_max=26000&size_min=0&size_max=300"
    )
    ut: dict[str, dict] = {}
    for extra, typ in (("&object_type=apartments", "bostad"),
                       ("&properties_true_false[]=student&object_type=apartments", "student")):
        svar = klient.json(SOK + quote(bas + extra, safe=""))
        if svar.get("total_nr_of_objects", 0) > len(svar.get("objects", [])):
            raise RuntimeError(f"Fick {len(svar['objects'])} av {svar['total_nr_of_objects']} objekt")
        for a in tolka(svar, kalla, typ):
            if i_kommunen(a["ort"]):
                ut.setdefault(a["id"], a)
    return list(ut.values())
