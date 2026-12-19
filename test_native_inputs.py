import unittest
from unittest.mock import patch
import main


class NativeInputTests(unittest.TestCase):
    def test_projection_import_not_exposed(self):
        self.assertNotIn('/admin/upload-projections-csv', {r.path for r in main.app.routes})
        self.assertIn('/admin/upload-dk-csv', {r.path for r in main.app.routes})
        self.assertIn('/admin/upload-actual-results-csv', {r.path for r in main.app.routes})

    def test_salary_file_ignores_forecast_and_ownership_columns(self):
        for role in ('OF', 'CPT', 'FLEX'):
            header = 'Name,Position,TeamAbbrev,Salary,AvgPointsPerGame,Roster Position'
            row = f'Player One,OF,BOS,5600,12.0,{role}'
            clean = main.convert_dk_csv_to_players(header + '\n' + row)
            vendor = main.convert_dk_csv_to_players(header + ',Projection,FPTS,Ownership,Ceiling\n' + row + ',99,99,98,150')
            self.assertTrue(clean)
            self.assertEqual(clean, vendor)

            self.assertEqual(clean[0]["projection"], 12)
            self.assertGreater(clean[0]["ownership"], 0)

    def test_no_average_uses_slate_peers(self):
        rows = main.convert_dk_csv_to_players(
            'Name,Position,TeamAbbrev,Salary,AvgPointsPerGame,Roster Position\n'
            'A,OF,BOS,4000,8,FLEX\nB,OF,BOS,3000,0,FLEX\nB,OF,BOS,4500,0,CPT')
        self.assertEqual([p['projection'] for p in rows], [8, 6, 6])

    def test_salary_only_snapshot_needs_verified_future_lock(self):
        future = {"game_info":"BOS@NYY 07/01/2099 07:00PM ET"}
        past = {"game_info":"BOS@NYY 07/01/2020 07:00PM ET"}
        with patch.object(main, "save_projection_snapshot") as save:
            self.assertFalse(main.save_native_slate_forecast([future, {}], "late", ""))
            self.assertFalse(main.save_native_slate_forecast([future, past], "late", ""))
            self.assertTrue(main.save_native_slate_forecast([future], "late", ""))
            save.assert_called_once()
            self.assertEqual(save.call_args.kwargs["source"],"dfs_edge_mlb_baseline")

    def test_format_isolation_and_prematch_evidence(self):
        p = {"name":"Player","team":"BOS","projection_source":"dfs_edge_mlb_baseline",
             "game_info":"BOS@NYY 07/01/2020 07:00PM ET","roster_position":"FLEX"}
        snap = {"slate_key":"sd1","captured_at":"2020-07-01T18:00:00+00:00",
                "players":[dict(p,roster_position="CPT"),p]}
        self.assertEqual(main.verified_mlb_forecast(snap, "sd1"), "showdown")
        self.assertIsNone(main.verified_mlb_forecast(snap, "other"))
        self.assertIsNone(main.verified_mlb_forecast(dict(snap,captured_at="2020-07-02T00:00:00+00:00"),"sd1"))
        self.assertEqual(main.mlb_result_pool(snap["players"]),[p])
        obs = [dict(name="Bat", raw_projection=10, actual=7, position="OF")]
        games = [dict(slate_key="a", forecast_format="classic",observations=obs),
                 dict(slate_key="b", forecast_format="showdown",observations=obs),
                 dict(slate_key="c", observations=obs)]
        self.assertEqual(main.native_mlb_model("classic",games)["training_slate_count"],1)
        self.assertEqual(main.native_mlb_model("showdown",games)["training_slate_count"],1)
        self.assertEqual(main.native_mlb_model("classic",[])["training_slate_count"],0)

    def test_ownership_checks_roster_total(self):
        rows = [{"actual_ownership":25} for _ in range(24)]
        self.assertEqual(main.mlb_ownership_scope(rows,True),"full_contest_player_pool")
        self.assertEqual(main.mlb_ownership_scope(rows,False),"partial_entered_lineup")
        self.assertEqual(main.mlb_ownership_scope([],True),"none")

    def test_snapshot_uses_only_deployed_columns(self):
        with patch.object(main,"load_slate_record",return_value={}), patch.object(main,"load_slate_metadata",return_value={}), patch.object(main,"projection_snapshot_path") as local, patch.object(main,"write_json_file"), patch.object(main,"supabase_data_request",return_value=[{}]) as remote:
            saved = main.save_projection_snapshot([], "sd", metadata={"lock_time":"future"})
            self.assertTrue(saved["persisted"])
            self.assertEqual(set(remote.call_args.kwargs["payload"]),{"slate_key","slate_date","captured_at","source","model_versions","calibration_model_version","players","player_count"})
