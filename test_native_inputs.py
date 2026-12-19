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
