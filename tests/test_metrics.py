import importlib.util
import tempfile
import unittest
from pathlib import Path

from pipelines.ingest import ROOT, Store
from semantic_layer import install, resolve_player


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "Requires DuckDB")
class Metrics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import duckdb
        cls.db = duckdb.connect()
        cls.db.execute("""
            create table player_identities as select * from (values
                ('A','Shared',['Red']),('B','Shared',['Blue']),('B','Alias',['Blue'])
            ) t(player_id,player,teams);
            alter table player_identities add column bowling_type varchar;
            create table deliveries as
            select 'm' as match_id, 'International T20' as competition, 'IT20' as match_type,
                inn as innings, n as delivery_number, 'Red' as batting_team,
                'X' as striker,'Y' as non_striker,'A' as striker_id,'B' as non_striker_id,
                'C' as bowler_id,'Right Arm Leg Spin' as bowler_bowling_type,
                0 as "over",0 as match_overs_reduced,0 as legal_balls_so_far,
                120 as legal_balls_remaining,0 as dot_ball,0 as is_boundary,
                bat as runs_off_bat, faced as ball_faced, legal as legal_delivery,
                runs as bowler_runs_conceded, wk as bowler_wickets,
                kind as wicket_type,p as player_dismissed,
                other_kind as other_wicket_type,q as other_player_dismissed
            from (values
              (1,1,2,1,0,3,0,null,null,null,null),
              (1,2,0,1,1,0,0,'retired hurt','X',null,null),
              (1,3,0,0,0,1,1,'run out','Y','stumped','X'),
              (3,1,6,1,1,6,0,null,null,null,null)
            ) t(inn,n,bat,faced,legal,runs,wk,kind,p,other_kind,q)
        """)
        install(cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_aliases(self):
        for name in ('Shared','Sha'):
            with self.assertRaises(LookupError):
                resolve_player(self.db,name)
        self.assertEqual(resolve_player(self.db,' shared ','Blue'),'B')
        self.assertEqual(resolve_player(self.db,'Alias'),'B')
        self.assertEqual(self.db.sql("select distinct league from regulation_balls").fetchall(), [('T20I',)])

    def test_boundaries(self):
        rows = self.db.sql("""select t20_phase('T20','IPL',i,0)
            from range(-1,21) t(i) order by i""").fetchall()
        self.assertEqual([r[0] for r in rows], [None]+['powerplay']*6+['middle']*10+['death']*4+[None])
        self.assertEqual(self.db.sql("""select t20_phase('T20','The Hundred',0,0),
            t20_phase('ODI','ODI',0,0),t20_phase('IT20','T20I',7,1),
            bowling_family(null)""").fetchone(), (None,None,None,'unknown'))

    def test_both_ends_and_super_over(self):
        self.assertEqual(self.db.sql("select count(*) from all_balls").fetchone(), (4,))
        self.assertEqual(self.db.sql("select batter_id,runs,balls,outs from batting_innings order by 1").fetchall(),
                         [('A',2,2,1),('B',0,0,1)])
        self.assertEqual(self.db.sql("select runs,balls,wickets from bowling_innings").fetchone(), (4,1,1))
        self.assertEqual(self.db.sql("select slot from dismissals where bowler_credit").fetchall(), [(2,)])

    def test_rates_and_exclusions(self):
        self.assertEqual(self.db.sql("""select economy(2,0),bowling_average(10,0),
            bowling_strike_rate(12,0),batting_average(42,0),batting_strike_rate(3,0),
            run_rate(0,0),pct(0,0)""").fetchone(), (None,)*7)
        self.assertEqual(self.db.sql("""select economy(10,12),economy(10,10,5),
            charged(4,null,1),charged(0,3,null),batting_strike_rate(5,4),
            credited('run out'),counts_as_out('retired not out'),counts_as_out('timed out')
            """).fetchone(), (5,5,5,3,125,False,False,True))

    def test_catalog(self):
        from semantic_layer.__main__ import catalog, describe
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            from shutil import copyfile
            config = Path(folder)/"config/project.json"
            config.parent.mkdir()
            copyfile(ROOT/"config/project.json",config)
            copyfile(ROOT/"VERSION", Path(folder)/"VERSION")
            self.assertEqual(catalog(Store(folder),['auction'])['auction']['status'],'not installed')
        self.db.execute("create table coverage as select 3 as known")
        report = describe(self.db,'tracking')
        self.assertEqual(report['relations']['regulation_balls']['rows'],3)
        self.assertEqual(report['coverage'],[{'known':3}])
