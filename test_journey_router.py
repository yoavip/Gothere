"""Synthetic fixtures only; no external network, paid quota or Google content."""
import copy
import json
import os
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

import google_routes as google
import journey_router as router

COORDS = (32.4, 35.1, 31.5, 34.8)
ORIGIN, DEST = "32.4,35.1", "31.5,34.8"
DEPART, ARRIVE = "2026-12-25T06:00:00+02:00", "2026-12-25T14:00:00+02:00"
CONFIG = {"GOOGLE_MAPS_API_KEY": "test-not-a-real-key", "DATABASE_URL": "test-dsn"}
QUOTA = {"month": "2026-12", "used": 1, "remaining": 999}


def transit(vehicle="BUS", depart="2026-12-25T04:30:00Z", arrive="2026-12-25T05:30:00Z"):
    return {"travelMode": "TRANSIT", "distanceMeters": 20000, "staticDuration": "3600s",
            "transitDetails": {"stopDetails": {"departureStop": {"name": "Synthetic A"},
                                                "arrivalStop": {"name": "Synthetic B"},
                                                "departureTime": depart, "arrivalTime": arrive},
                               "transitLine": {"nameShort": "TEST", "vehicle": {"type": vehicle}}}}


def route(*steps):
    return {"duration": "7200s", "distanceMeters": 40000, "legs": [{"steps": list(steps)}]}


def response(*routes):
    return {"status": "ok" if routes else "no_routes", "provider": "google_routes",
            "evidence_kind": "provider_estimate", "live_basis_verified": False,
            "attribution": "Google Maps", "routes": list(routes), "quota": QUOTA}


class TestGoogleRequest(unittest.TestCase):
    def test_departure_arrival_alternatives_preferences(self):
        body = google.build_request(*COORDS, arrival_time=ARRIVE,
                                    preferred_transit_modes=["TRAIN", "BUS"],
                                    transit_routing_preference="FEWER_TRANSFERS")
        self.assertEqual(body["arrivalTime"], "2026-12-25T12:00:00Z")
        self.assertNotIn("departureTime", body)
        self.assertTrue(body["computeAlternativeRoutes"])
        self.assertEqual(body["transitPreferences"]["allowedTravelModes"], ["TRAIN", "BUS"])
        self.assertEqual(body["transitPreferences"]["routingPreference"], "FEWER_TRANSFERS")
        self.assertEqual(google.build_request(*COORDS, departure_time=DEPART)["departureTime"],
                         "2026-12-25T04:00:00Z")

    def test_drive_traffic_and_no_walk_time(self):
        body = google.build_request(*COORDS, mode="DRIVE", departure_time=DEPART)
        self.assertEqual(body["routingPreference"], "TRAFFIC_AWARE")
        self.assertNotIn("transitPreferences", body)
        with self.assertRaises(ValueError):
            google.build_request(*COORDS, mode="WALK", departure_time=DEPART)
        with self.assertRaises(ValueError):
            google.build_request(*COORDS, mode="DRIVE", arrival_time=ARRIVE)

    def test_invalid_before_quota(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota") as reserve:
            for kwargs in ({"arrival_time": ARRIVE, "departure_time": DEPART},
                           {"departure_time": "2026-12-25T06:00:00"},
                           {"preferred_transit_modes": ["INVALID"]},
                           {"mode": "WALK", "preferred_transit_modes": ["BUS"]}):
                with self.assertRaises(ValueError):
                    router.google_plan(*COORDS, **kwargs)
            with self.assertRaises(ValueError):
                router.google_plan(float("nan"), *COORDS[1:])
            reserve.assert_not_called()

    def test_transport_uses_key_header_no_redirect_and_attribution(self):
        mock_opener = MagicMock()
        mock_opener.open.return_value.__enter__.return_value = BytesIO(json.dumps(
            {"routes": [route(transit())]}).encode())
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(google, "build_opener", return_value=mock_opener) as factory:
            res = google.execute(google.build_request(*COORDS))
        self.assertIs(factory.call_args.args[0], google.NoRedirect)
        req = mock_opener.open.call_args.args[0]
        self.assertNotIn(CONFIG["GOOGLE_MAPS_API_KEY"], req.full_url)
        self.assertEqual(req.get_header("X-goog-api-key"), CONFIG["GOOGLE_MAPS_API_KEY"])
        self.assertEqual(res["attribution"], "Google Maps")
        self.assertFalse(res["live_basis_verified"])
        self.assertNotIn(CONFIG["GOOGLE_MAPS_API_KEY"], json.dumps(res))

    def test_empty_and_bad_response(self):
        def opener(payload):
            m = MagicMock()
            m.open.return_value.__enter__.return_value = BytesIO(payload)
            return m
        with patch.dict(os.environ, CONFIG, clear=True):
            with patch.object(google, "build_opener", return_value=opener(b"{}")):
                self.assertEqual(google.execute(google.build_request(*COORDS))["status"], "no_routes")
            with patch.object(google, "build_opener", return_value=opener(b'{"routes":1}')):
                with self.assertRaises(google.GoogleRouteError):
                    google.execute(google.build_request(*COORDS))


class TestJourneyRouter(unittest.TestCase):
    def test_config_without_probe(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota") as reserve:
            caps = router.routing_capabilities()
            self.assertTrue(caps["configured"])
            self.assertEqual(caps["providers"], ["google_routes"])
            self.assertEqual(caps["automatic_provider"], "google_routes")
            self.assertTrue(caps["google_configuration"]["automatic_selection_enabled"])
            self.assertEqual(caps["google_routes"], "configured")
            reserve.assert_not_called()

    def test_disabled_path_does_not_spend(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(router, "reserve_quota") as reserve:
            self.assertEqual(router.google_plan(*COORDS)["status"], "not_configured")
            reserve.assert_not_called()
        with patch.dict(os.environ, {**CONFIG, "GOOGLE_ROUTE_FALLBACK_ENABLED": "false"}, clear=True), patch.object(router, "reserve_quota") as reserve:
            self.assertEqual(router.plan(ORIGIN, DEST)["status"], "explicit_provider_required")
            reserve.assert_not_called()

    def test_quota_fail_closed_and_no_secret(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota", side_effect=RuntimeError("unavailable " + CONFIG["DATABASE_URL"])), patch.object(google, "execute") as upstream:
            result = router.google_plan(*COORDS)
            self.assertEqual(result["status"], "quota_unavailable")
            self.assertNotIn(CONFIG["DATABASE_URL"], json.dumps(result))
            upstream.assert_not_called()
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota", side_effect=RuntimeError("Google monthly quota exhausted")), patch.object(google, "execute") as upstream:
            self.assertEqual(router.google_plan(*COORDS)["status"], "quota_exhausted")
            upstream.assert_not_called()

    def test_one_reservation_for_alternatives_and_provider_failure(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota", return_value=QUOTA) as reserve, patch.object(google, "execute", return_value=response(route(transit()), route(transit("RAIL")))) as execute:
            out = router.google_plan(*COORDS, alternatives=True)
            self.assertEqual(len(out["routes"]), 2)
            self.assertEqual(out["quota"], QUOTA)
            reserve.assert_called_once()
            execute.assert_called_once()
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "reserve_quota", return_value=QUOTA) as reserve, patch.object(google, "execute", side_effect=google.GoogleRouteError("provider_quota_limited", 429)):
            out = router.google_plan(*COORDS)
            self.assertEqual(out["status"], "provider_quota_limited")
            self.assertEqual(out["http_status"], 429)
            reserve.assert_called_once()

    def test_explicit_provider_filters_soft_modes_walk_and_transfers(self):
        good = route(transit("BUS"), {"travelMode": "WALK", "distanceMeters": 100, "staticDuration": "80s"})
        rail = route(transit("RAIL"))
        too_far = route(transit(), {"travelMode": "WALK", "distanceMeters": 2000})
        two_buses = route(transit(), transit(depart="2026-12-25T05:31:00Z", arrive="2026-12-25T06:00:00Z"))
        with patch.object(router, "google_plan", return_value=response(good, rail, too_far, two_buses)) as remote:
            out = router.plan(ORIGIN, DEST, arrive_by=ARRIVE, max_walk_meters=500,
                              max_transfers=0, results=3, modes="3", provider="google_routes")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["filtered_or_unverified"], 3)
        self.assertEqual(out["provider_route_count"], 4)
        self.assertEqual(len(out["itineraries"]), 1)
        item = out["itineraries"][0]
        self.assertEqual(item["walkMeters"], 100)
        self.assertEqual(item["transfers"], 0)
        self.assertTrue(item["walk_is_estimated"])
        self.assertEqual(item["first_boarding_at"], "2026-12-25T04:30:00Z")
        self.assertNotIn("routes", out)
        self.assertEqual(remote.call_args.kwargs["arrival_time"], ARRIVE)
        self.assertEqual(remote.call_args.kwargs["preferred_transit_modes"], ["BUS"])

    def test_malformed_unknown_and_overlapping_steps_not_matching(self):
        bad = copy.deepcopy(transit())
        del bad["transitDetails"]["stopDetails"]["arrivalTime"]
        unknown_walk = {"travelMode": "WALK"}
        overlapping = route(transit(), transit())
        with patch.object(router, "google_plan", return_value=response(route(bad), route(transit(), unknown_walk), overlapping)):
            out = router.plan(ORIGIN, DEST, provider="google_routes")
        self.assertEqual(out["status"], "no_matching_itinerary")
        self.assertEqual(out["filtered_or_unverified"], 3)

    def test_stop_id_requires_coordinates_without_charge(self):
        with patch.object(router, "google_plan") as provider:
            self.assertEqual(router.plan("stop:1234", DEST, provider="google_routes")["status"], "requires_coordinates")
            self.assertEqual(router.plan(ORIGIN, DEST, modes="4", provider="google_routes")["status"], "unsupported_modes")
            provider.assert_not_called()

    def test_automatic_selection_default_and_provenance(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(router, "google_plan", return_value=response(route(transit()))) as remote:
            self.assertEqual(router.routing_capabilities()["automatic_provider"], "google_routes")
            self.assertEqual(router.plan(ORIGIN, DEST)["status"], "ok")
            remote.assert_called_once()
        with patch.dict(os.environ, {**CONFIG, "FREEBUS_BASE_URL": "https://example.test", "GOOGLE_ROUTE_FALLBACK_ENABLED": "true"}, clear=True), patch.object(router.freebus, "plan", return_value={"provider": "freebus", "status": "unavailable"}) as original, patch.object(router, "google_plan", return_value=response(route(transit()))):
            self.assertEqual(router.plan(ORIGIN, DEST)["fallback_from"], {"provider": "freebus", "status": "unavailable"})
            original.assert_called_once()

    def test_freebus_keeps_priority_and_explicit_selection_never_falls_back(self):
        with patch.dict(os.environ, {**CONFIG, "FREEBUS_BASE_URL": "https://example.test", "GOOGLE_ROUTE_FALLBACK_ENABLED": "true"}, clear=True), patch.object(router.freebus, "plan", return_value={"provider": "freebus", "status": "ok"}), patch.object(router, "google_plan") as remote:
            self.assertEqual(router.plan(ORIGIN, DEST)["provider"], "freebus")
            remote.assert_not_called()
        with patch.dict(os.environ, {**CONFIG, "GOOGLE_ROUTE_FALLBACK_ENABLED": "true"}, clear=True), patch.object(router.freebus, "plan", return_value={"provider": "freebus", "status": "not_configured"}), patch.object(router, "google_plan") as remote:
            self.assertEqual(router.plan(ORIGIN, DEST, provider="freebus")["provider"], "freebus")
            remote.assert_not_called()


if __name__ == "__main__":
    unittest.main()
