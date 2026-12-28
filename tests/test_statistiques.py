"""Statistiques du tableau Énergie (linky:<PRM> / linky_prod:<PRM>)."""

from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.conso_enedis.const import (
    CONF_PLAGES_HC,
    CONF_PRODUCTION,
    CONF_STATISTIQUES,
)
from custom_components.conso_enedis.statistiques import metadata, par_heure

from .test_integration import PRM, FauxEnedis, entree, installer


@pytest.fixture
async def paris(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-11-10 08:00:00+01:00")
    return freezer


async def lire(hass, sid, debut):
    res = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, debut, None, {sid}, "hour", None, {"state", "sum"}
    )
    return res.get(sid, [])


async def test_par_heure(hass, paris):
    points = [(datetime(2026, 11, 8, 0, 0), 500.0, 30), (datetime(2026, 11, 8, 0, 30), 300.0, 30),
              (datetime(2026, 11, 8, 1, 0), 100.0, 30)]
    heures = par_heure(points, None)
    assert [(h.hour, v) for h, v in heures] == [(0, 800.0), (1, 100.0)]
    assert heures[0][0].utcoffset() == timedelta(hours=1)
    assert par_heure(points, heures[0][0]) == heures[1:]


async def test_premier_import_30_jours(hass, paris):
    faux = FauxEnedis(date(2026, 11, 9))
    await installer(hass, entree({CONF_PRODUCTION: True, CONF_PLAGES_HC: "", CONF_STATISTIQUES: True}), faux)
    await async_wait_recording_done(hass)

    conso = await lire(hass, f"linky:{PRM}", dt_util.parse_datetime("2026-10-01 00:00:00+00:00"))
    # 1000 W en continu = 1000 Wh par heure ; 30 jours ramenés en 5 tranches de 7 jours au plus
    assert conso[0]["state"] == pytest.approx(1000)
    assert dt_util.utc_from_timestamp(conso[0]["start"]) == dt_util.parse_datetime("2026-10-10 22:00:00+00:00")
    assert conso[-1]["sum"] == pytest.approx(len(conso) * 1000)
    prod = await lire(hass, f"linky_prod:{PRM}", dt_util.parse_datetime("2026-10-01 00:00:00+00:00"))
    assert len(prod) == len(conso)


async def test_reprise_apres_ha_linky(hass, paris):
    # ha-linky s'est arrêté le 8 novembre à 23 h avec une somme de 5 000 000 Wh
    fin_ha_linky = dt_util.parse_datetime("2026-11-08 22:00:00+00:00")  # 23:00 heure de Paris
    async_add_external_statistics(
        hass, metadata(PRM, False), [StatisticData(start=fin_ha_linky, state=900.0, sum=5_000_000.0)]
    )
    await async_wait_recording_done(hass)

    faux = FauxEnedis(date(2026, 11, 9))
    await installer(hass, entree({CONF_PRODUCTION: False, CONF_PLAGES_HC: "", CONF_STATISTIQUES: True}), faux)
    await async_wait_recording_done(hass)

    courbes = [a for a in faux.appels if a[0] == "courbe_de_charge_consommation"]
    assert courbes == [("courbe_de_charge_consommation", date(2026, 11, 9), date(2026, 11, 10))]
    stats = await lire(hass, f"linky:{PRM}", fin_ha_linky)
    assert len(stats) == 25  # l'heure d'ha-linky + les 24 heures du 9 novembre
    assert stats[1]["sum"] == pytest.approx(5_001_000)
    assert stats[-1]["sum"] == pytest.approx(5_024_000)


async def test_a_jour_aucun_appel_de_courbe(hass, paris):
    fin = dt_util.parse_datetime("2026-11-09 22:00:00+00:00")  # 9 novembre 23 h : déjà à jour
    async_add_external_statistics(hass, metadata(PRM, False), [StatisticData(start=fin, state=1.0, sum=10.0)])
    await async_wait_recording_done(hass)
    faux = FauxEnedis(date(2026, 11, 9))
    with patch("custom_components.conso_enedis.api.ConsoApiClient.async_get", new_callable=AsyncMock, side_effect=faux.appel):
        await installer(hass, entree({CONF_PRODUCTION: False, CONF_PLAGES_HC: "", CONF_STATISTIQUES: True}), faux)
    assert not [a for a in faux.appels if a[0].startswith("courbe")]


async def test_cout_hp_hc(hass, paris):
    from custom_components.conso_enedis.const import CONF_PRIX_HC, CONF_PRIX_HP

    faux = FauxEnedis(date(2026, 11, 9))
    options = {CONF_PRODUCTION: False, CONF_PLAGES_HC: "22:00-06:00", CONF_STATISTIQUES: True,
               CONF_PRIX_HP: 0.2, CONF_PRIX_HC: 0.1}
    await installer(hass, entree(options), faux)
    await async_wait_recording_done(hass)

    debut = dt_util.parse_datetime("2026-11-08 23:00:00+00:00")  # 9 novembre minuit, heure de Paris
    cout = await lire(hass, f"linky:{PRM}_cost", debut)
    assert len(cout) == 24
    par_heure_locale = {dt_util.as_local(dt_util.utc_from_timestamp(c["start"])).hour: c["state"] for c in cout}
    # 1000 Wh par heure : 0,10 € en heures creuses (22 h - 6 h), 0,20 € en heures pleines
    assert par_heure_locale[3] == pytest.approx(0.1)
    assert par_heure_locale[12] == pytest.approx(0.2)
    assert par_heure_locale[22] == pytest.approx(0.1)
    assert cout[-1]["sum"] - cout[0]["sum"] + cout[0]["state"] == pytest.approx(8 * 0.1 + 16 * 0.2)
    # Même période que l'énergie : premier import sur 30 jours
    conso = await lire(hass, f"linky:{PRM}", dt_util.parse_datetime("2026-10-01 00:00:00+00:00"))
    tout = await lire(hass, f"linky:{PRM}_cost", dt_util.parse_datetime("2026-10-01 00:00:00+00:00"))
    assert len(tout) == len(conso)


def test_cout_demi_heure_a_cheval():
    from custom_components.conso_enedis.donnees import parse_plages
    from custom_components.conso_enedis.statistiques import cout_par_heure

    points = [(datetime(2026, 12, 27, 20, 0), 200.0, 30), (datetime(2026, 12, 27, 20, 30), 1000.0, 30),
              (datetime(2026, 12, 27, 21, 0), 1200.0, 30)]
    # 20:30-21:00 : 6 min à 400 W puis 24 min à 2400 W = 40 Wh en HP, 960 Wh en HC
    heures = cout_par_heure(points, None, parse_plages("20:36-04:36"), 0.2, 0.1)
    assert heures[0][1] == pytest.approx(0.24 * 0.2 + 0.96 * 0.1, abs=1e-5)


async def test_cout_reprise_apres_ha_linky(hass, paris):
    from custom_components.conso_enedis.const import CONF_PRIX_HP
    from custom_components.conso_enedis.statistiques import metadata_cout

    fin = dt_util.parse_datetime("2026-11-08 22:00:00+00:00")
    async_add_external_statistics(hass, metadata(PRM, False), [StatisticData(start=fin, state=900.0, sum=5_000_000.0)])
    async_add_external_statistics(hass, metadata_cout(PRM), [StatisticData(start=fin, state=0.2, sum=1000.0)])
    await async_wait_recording_done(hass)

    faux = FauxEnedis(date(2026, 11, 9))
    options = {CONF_PRODUCTION: False, CONF_PLAGES_HC: "", CONF_STATISTIQUES: True, CONF_PRIX_HP: 0.25}
    await installer(hass, entree(options), faux)
    await async_wait_recording_done(hass)

    # Une seule courbe lue pour l'énergie et le coût
    assert len([a for a in faux.appels if a[0] == "courbe_de_charge_consommation"]) == 1
    cout = await lire(hass, f"linky:{PRM}_cost", fin)
    assert len(cout) == 25
    assert cout[-1]["sum"] == pytest.approx(1000 + 24 * 0.25)


async def test_sans_prix_pas_de_cout(hass, paris):
    faux = FauxEnedis(date(2026, 11, 9))
    await installer(hass, entree({CONF_PRODUCTION: False, CONF_PLAGES_HC: "", CONF_STATISTIQUES: True}), faux)
    await async_wait_recording_done(hass)
    assert await lire(hass, f"linky:{PRM}_cost", dt_util.parse_datetime("2026-10-01 00:00:00+00:00")) == []
