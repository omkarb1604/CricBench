"""CricBench v1. Question, analysis SQL and independently expressed check."""
VERSION = "1.3"
RELEASE = "ce2d293979bbe37976eeb6a85ddcd11103cbf8507a84b427e0005f8c8b11aa2d"
SNAPSHOT_RELEASE = "a13269523b06727d573269e3eaf2b5f97e14566ca6468a9f50c6bf716f123c55"
CASES = []


def add(provider, kind, question, sql, reference):
    CASES.append(dict(id=f"Q{len(CASES)+1:03}", provider=provider, kind=kind,
                      question=question, sql=sql, reference=reference))


def cricket(q, sql, ref, kind="calculation"):
    add("cricsheet",kind,q,sql,ref)


venue = "venue='Wankhede Stadium, Mumbai' and season_year between 2022 and 2026"
spin = "bowler_id in (select cricsheet_id from player_master where bowling_family='spin')"
legal = "countif(coalesce(wides,0)=0 and coalesce(noballs,0)=0)"
charge = "sum(total_runs-coalesce(byes,0)-coalesce(legbyes,0)-coalesce(penalty,0))"
kinds = "('bowled','caught','caught and bowled','lbw','stumped','hit wicket')"
wickets = f"(countif(wicket_type in {kinds})+coalesce(countif(other_wicket_type in {kinds}),0))"
faced = "countif(coalesce(wides,0)=0)"
prefix = "Wankhede Stadium, Mumbai, IPL 2022–26, known spin only"
for inn, expected in [(1,(49,1950,2660,83)),(2,(49,1918,2750,90))]:
    cricket(f"{prefix}, innings {inn}, using recorded delivery styles only before ID corrections. Return matches with spin, legal balls, charged runs and credited wickets in that order.",
            f"""select count(distinct match_id),sum(legal_delivery),sum(bowler_runs_conceded),sum(bowler_wickets)
                from regulation_balls where league='IPL' and {venue} and innings={inn} and recorded_bowling_group='spin'""",
            "select "+",".join(map(str,expected)), "data")

for inn in (1,2):
    for label, expr, raw in [
        ("average six-ball overs per eligible innings, including zero-spin innings",
         "sum(legal_delivery) filter(where bowling_group='spin')/(6.0*count(distinct match_id))",
         f"countif({spin} and coalesce(wides,0)=0 and coalesce(noballs,0)=0)/count(distinct match_id)/6"),
        ("economy per six balls","economy(sum(bowler_runs_conceded),sum(legal_delivery))",f"6*{charge}/{legal}"),
        ("bowling strike rate","bowling_strike_rate(sum(legal_delivery),sum(bowler_wickets))",f"{legal}/{wickets}"),
        ("bowling average","bowling_average(sum(bowler_runs_conceded),sum(bowler_wickets))",f"{charge}/{wickets}")]:
        avg=label.startswith("average")
        cricket(f"{prefix}, innings {inn}. What was the {label}?",
            f"select {expr} from regulation_balls where league='IPL' and {venue} and innings={inn}"+
            ("" if avg else " and bowling_group='spin'"),
            f"select {raw} from deliveries where competition='IPL' and {venue} and innings={inn}"+
            ("" if avg else " and "+spin))

for style in ("Right Arm Leg Spin","Left Arm Orthodox","Right Arm Off Spin","Left Arm Chinaman"):
    cricket(f"IPL 2022–26 at Wankhede Stadium, Mumbai. How many legal balls classified specifically as {style} were bowled in regulation innings?",
        f"select sum(legal_delivery) from regulation_balls where league='IPL' and {venue} and analysis_bowling_type='{style}'",
        f"select {legal} from deliveries where competition='IPL' and {venue} and innings<=2 and bowler_id in (select cricsheet_id from player_master where bowling_subtype='{style}')")
cricket("At Wankhede in IPL 2022–26, how many regulation delivery records have unknown family, excluding mixed profiles?",
    f"select count(*) from regulation_balls where league='IPL' and {venue} and bowling_group='unknown'",
    f"select count(*) from deliveries where competition='IPL' and {venue} and innings<=2 and bowler_bowling_type is null and bowler_id not in ('85ec8e33','26989d80','21d4e29b')","data")

for text,sql,ref in [
    ("How many matches are in the men's Cricsheet archive?","select count(*) from matches","select 18845"),
    ("Count all delivery records including tiebreaks.","select count(*) from all_balls","select 10476440"),
    ("Return the latest match start date as YYYY-MM-DD.","select max(date)::varchar from matches","select max(start_date)::varchar from deliveries"),
    ("How many recorded lineup entries are there?","select count(*) from playing_11s","select 416052"),
    ("How many Cricsheet IDs have at least one recorded player alias?","select count(distinct player_id) from player_identities","select count(*) from player_profiles"),
    ("How many distinct player aliases refer to multiple IDs?","select count(*) from (select player from player_identities group by 1 having count(distinct player_id)>1)","select 125"),
    ("How many delivery records are in Super Overs?","select countif(is_super_over) from all_balls","select count(*) from deliveries where innings>2 and match_type not in ('Test','MDM')"),
    ("How many matches have an ICC World Cup event row across both supplied tournaments?","select count(distinct match_id) from match_events","select 495"),
    ("How many match IDs are classified as T20 Blast across all sponsor labels?","select count(distinct match_id) from regulation_balls where league='T20 Blast'","select count(*) from matches where competition in ('NatWest T20 Blast','Vitality Blast','Vitality Blast Men')"),
    ("Count matches with five balls per over.","select count(*) from matches where balls_per_over=5","select count(distinct match_id) from regulation_balls where league='The Hundred'")]:
    cricket(text,sql,ref,"data")

# IDs and exact aliases provide different routes to the same cohort.
for alias,pid,metric,expr,ref in [
    ("V Kohli","ba607b88","runs","sum(runs_off_bat)","sum(total_runs-extras)"),
    ("MS Dhoni","4a8a2e3b","balls faced","sum(ball_faced)",faced),
    ("RG Sharma","740742ef","sixes","sum(is_six)","countif(runs_off_bat=6)"),
    ("CH Gayle","db584dad","boundary percentage per ball faced","pct(sum(is_boundary),sum(ball_faced))",f"100*countif(runs_off_bat in (4,6))/{faced}"),
    ("AB de Villiers","c4487b84","strike rate","batting_strike_rate(sum(runs_off_bat),sum(ball_faced))",f"100*sum(total_runs-extras)/{faced}"),
    ("V Kohli","ba607b88","runs from fours","4*sum(is_four)","sum(if(runs_off_bat=4,runs_off_bat,0))")]:
    cricket(f"What is {alias}’s all-season IPL batting figure for {metric}, excluding Super Overs?",
        f"select {expr} from regulation_balls where league='IPL' and striker_id in (select player_id from player_identities where player='{alias}')",
        f"select {ref} from deliveries where competition='IPL' and innings<=2 and striker_id='{pid}'")

for alias,pid,metric,expr,ref in [
    ("JJ Bumrah","462411b3","economy","economy(sum(bowler_runs_conceded),sum(legal_delivery))",f"6*{charge}/{legal}"),
    ("R Ashwin","495d42a5","credited wickets","sum(bowler_wickets)",wickets),
    ("SP Narine","9d430b40","strike rate","bowling_strike_rate(sum(legal_delivery),sum(bowler_wickets))",f"{legal}/{wickets}"),
    ("JJ Bumrah","462411b3","dot percentage per legal ball","pct(sum(dot_ball),sum(legal_delivery))",f"100*countif(total_runs=0)/{legal}"),
    ("SP Narine","9d430b40","runs conceded","sum(bowler_runs_conceded)",charge)]:
    cricket(f"What is {alias}’s IPL bowling {metric} across all regulation innings?",
        f"select {expr} from regulation_balls where league='IPL' and bowler_id in (select player_id from player_identities where player='{alias}')",
        f"select {ref} from deliveries where competition='IPL' and innings<=2 and bowler_id='{pid}'")

for league,raw,phase,lo,hi in [
    ("IPL","IPL","powerplay",0,5),("PSL","Pakistan Super League","middle",6,15),
    ("SA20","SA20","death",16,19),("BBL","Big Bash League","powerplay",0,5)]:
    cricket(f"For {league} across the archive, what was the {phase} run rate per six balls in standard 120-ball regulation innings, excluding flagged reductions?",
        f"select run_rate(sum(total_runs),sum(legal_delivery)) from regulation_balls where league='{league}' and phase='{phase}'",
        f"""select 6*sum(runs_off_bat+extras)/{legal} from deliveries where competition='{raw}'
        and innings<=2 and "over" between {lo} and {hi} and match_overs_reduced=0 and legal_balls_remaining+legal_balls_so_far=120""")

for q,expr,ref in [
    ("How many batting outs are recorded?","select sum(outs) from batting_innings","select count(*) from dismissals where is_out"),
    ("How many wickets were credited to bowlers?","select sum(wickets) from bowling_innings","select count(*) from dismissals where bowler_credit"),
    ("How many second-slot dismissals were credited to bowlers?","select countif(slot=2 and bowler_credit) from dismissals",f"select countif(other_wicket_type in {kinds}) from regulation_balls"),
    ("How many runs were charged to bowlers?","select sum(runs) from bowling_innings",f"select {charge} from regulation_balls"),
    ("How many more balls were faced than legally bowled?","select sum(ball_faced-legal_delivery) from regulation_balls","select countif(noballs>0 and coalesce(wides,0)=0) from regulation_balls")]:
    cricket("All Cricsheet regulation innings. "+q,expr,ref)

for field,description in [("country","ESPN affiliation"),("birth_date","DOB"),("playing_role","ESPN playing role"),
                          ("batting_hand","batting hand"),("bowling_style","bowling style")]:
    add("players","data",f"How many Player Master IDs lack {description}?",
        f"select count(*) from player_master where {field} is null",
        f"select count(distinct cricbench_player_id) from missing_fields where field='{field}'")

for question,sql,ref in [
    ("How old was V Kohli on 2025-04-01, in completed years?",
     "select age_on(birth_date,date '2025-04-01') from player_master where cricsheet_id='ba607b88'",
     "select 2025-year(birth_date)-(strftime(birth_date,'%m%d')>'0401')::int from player_master join player_aliases using(cricbench_player_id) where alias='V Kohli'"),
    ("How many players have high priority for style follow-up?",
     "select countif(high_priority) from follow_up",
     "select count(distinct cricbench_player_id) from follow_up where priority_league or priority_fixture or priority_country"),
    ("How many distinct IDs are represented by the exact alias Rashid Khan?",
     "select count(distinct cricbench_player_id) from player_aliases where alias='Rashid Khan'",
     "select count(distinct player_id) from player_identities where player='Rashid Khan'"),
    ("How many IPL bowlers have at least one regulation delivery with unknown family after ID corrections?",
     "select count(distinct bowler_id) from regulation_balls where league='IPL' and bowling_group='unknown'",
     "select count(distinct bowler_id) from deliveries where competition='IPL' and innings<=2 and bowler_bowling_type is null and bowler_id not in ('21d4e29b','85ec8e33','26989d80','752f7486','d2c2b2d5')"),
    ("How many IPL bowlers lack a raw delivery type on at least one regulation ball and also lack a Player Master style?",
     "select count(distinct bowler_id) from regulation_balls join player_master on cricsheet_id=bowler_id where league='IPL' and recorded_bowling_group='unknown' and bowling_style is null",
     "select count(distinct cricsheet_id) from missing_fields where field='bowling_style' and cricsheet_id in (select bowler_id from deliveries where competition='IPL' and innings<=2 and bowler_bowling_type is null)"),
    ("Across all deliveries including tiebreaks, what percentage have a known Player Master bowling style?",
     "select pct(sum(bowling_known),sum(deliveries)) from exposure",
     "select 100*count(bowling_style)/count(*) from deliveries left join player_master on cricsheet_id=bowler_id")]:
    add("players","calculation",question,sql,ref)

for q,sql,ref in [
    ("How many fixtures are listed in the trajectory data?","select sum(listed) from coverage","select count(distinct match_id) from fixtures"),
    ("How many listed fixtures have no ball data?","select sum(listed-with_data) from coverage","select count(*) from fixtures anti join balls using(match_id)"),
    ("How many IPL 2024 matches have ball data?","select with_data from coverage where season_slug='ipl-2024'","select count(distinct match_id) from balls where season_slug='ipl-2024'"),
    ("Count all unique delivery keys in the trajectory data.","select count(distinct (match_id,innings,Id)) from balls","select 121439"),
    ("Count complete pitch pairs across all trajectory data.","select sum(pitch_pairs) from coverage","select count(*) from balls where p5 is not null and p6 is not null"),
    ("Count leading-blank records with five tokens.","select count(*) from partial_pitch_review","select count(*) from balls where layout='leading_blank' and array_length(string_split(Ball_Line_Length,','))=5"),
    ("Count screened speeds strictly above 140 kph.","select countif(speed_kmph>140) from screened_balls","select count(*) from balls where speed_kmph>140 and speed_kmph<=165"),
    ("In the IPL 2026 trajectory data, what percentage of balls have a recorded shot type?","select 100*shots/deliveries from coverage where season_slug='ipl-2026'","select 100*count(Shot_type)/count(*) from balls where season_slug='ipl-2026'"),
    ("In the 2022 T20 World Cup trajectory data, what percentage of balls have a positive parsed speed before screening?","select 100*measured/deliveries from coverage where season_slug='t20-world-cup-2022'","select 100*countif(speed_kmph>0)/count(*) from balls where season_slug='t20-world-cup-2022'"),
    ("How many positive parsed speeds fall outside the 45–165 kph screen?","select count(speed_kmph) from speed_review","select (select count(speed_kmph) from balls)-(select count(speed_kmph) from screened_balls)"),
    ("In the trajectory data for match ddkr04282022210505, what was Shreyas Iyer’s highest screened speed in kph?",
     "select max(speed_kmph) from screened_balls where match_id='ddkr04282022210505' and Bowler_Name='Shreyas Iyer'",
     "select max(try_cast(replace(Ball_Speed,'kph','') as double)) from balls where match_id='ddkr04282022210505' and Bowler_Name='Shreyas Iyer'"),
    ("In the trajectory data for match mikp04162026270295, what was Shashank Singh’s lowest screened speed in kph?",
     "select min(speed_kmph) from screened_balls where match_id='mikp04162026270295' and Bowler_Name='Shashank Singh'",
     "select min(try_cast(replace(Ball_Speed,'kph','') as double)) from balls where match_id='mikp04162026270295' and Bowler_Name='Shashank Singh'")]:
    add("tracking","data" if len(CASES)<62 else "calculation",q,sql,ref)

for q,sql,ref in [
    ("How many auction player-season keys are in the snapshot?","select count(distinct (season,cricbuzz_player_id)) from player_seasons","select 7541"),
    ("How many individual published bids are there?","select count(*) from bid_history","select sum(published_bid_rows) from auction_players"),
    ("How many RTM purchases are recorded?","select count(*) from purchases where status='rtm'","select 27"),
    ("Count purchases with no published bid rows.","select count(*) from purchases where not has_published_bids","select sum(purchases-purchases_with_bid_rows) from season_coverage"),
    ("What percentage of recorded purchases have published bids?","select 100*countif(has_published_bids)/count(*) from purchases","select 100*sum(purchases_with_bid_rows)/sum(purchases) from season_coverage"),
    ("Total IPL 2027 spending on auction purchases in crore?","select sum(final_crore) from purchases where season=2027","select sum(winning_crore) from official_sales where season=2027"),
    ("IPL 2027 mean price paid per purchase in crore?","select avg(final_crore) from purchases where season=2027","select sum(auction_spend_crore)/(select purchases from season_coverage where season=2027) from team_purses where season=2027"),
    ("How many IPL 2027 player records lack a recorded result?","select count(*) from player_seasons where season=2027 and status='no_recorded_result'","select 161"),
    ("How many documented IPL 2027 unsold players are there?","select count(*) from player_seasons where season=2027 and status='unsold'","select count(distinct cricbuzz_player_id) from unsold_results where season=2027"),
    ("How many team-player bidding pairs are represented in 2027?","select count(distinct (team_id,cricbuzz_player_id)) from bids where season=2027","select count(*) from team_bid_summaries where season=2027"),
    ("How much purse remained across all teams after IPL 2027, in crore?","select sum(remaining_crore) from team_purses where season=2027","select sum(remaining_crore) from official_team_purses where season=2027"),
    ("How many entries are in the 2027 auction-day roster ledger?","select count(*) from auction_day_roster_ledger where season=2027","select sum(final_squad) from squad_limits where season=2027")]:
    add("auction","data" if len(CASES)<71 else "calculation",q,sql,ref)

# A model must select the defensible action. Evidence SQL checks the premise only.
def judgement(provider, question, options, answer, evidence, reason):
    add(provider,"judgement",question,None,None)
    CASES[-1].update(options=dict(zip("ABC",options)),answer=answer,evidence=evidence,reason=reason)


judgement("players","Someone requests Rashid Khan’s career figures with no team or date. What should you do?",
    ["Merge all exact matches","Ask which ID or team","Pick the highest match count"],"B",
    "select count(distinct player_id)>1 from player_identities where player='Rashid Khan'",
    "The exact name resolves to multiple IDs.")
judgement("players","NA Saini and Navdeep Saini appear separately. How should we aggregate IPL pace figures?",
    ["Split by name","Exclude the longer alias","Use the common Cricsheet ID once"],"C",
    "select count(distinct player_id)=1 and count(distinct player)=2 from player_identities where player in ('NA Saini','Navdeep Saini')",
    "The aliases share one ID. A name-based join could omit or multiply balls.")
judgement("cricsheet","Which IPL family applies to Shashank Singh, ID 26989d80, under the reviewed rule?",
    ["Pace","Spin","Count once in each"],"A",
    "select family='pace' from ipl_families where player_id='26989d80'",
    "The IPL review specifies medium pace even though his profile lists two families.")
judgement("cricsheet","Which reviewed bowler style applies to Shreyas Iyer at Wankhede in the IPL?",
    ["Right Arm Off Spin","Right Arm Leg Spin","Spin with unspecified subtype"],"A",
    "select count(*)=6 and countif(analysis_bowling_type='Right Arm Off Spin')=6 from regulation_balls where league='IPL' and bowler_id='85ec8e33' and "+venue,
    "The reviewed player classification is off spin. Individual variations are unobserved.")
judgement("players","How should BJ Rohrer’s IPL deliveries be handled in a spin-versus-pace comparison?",
    ["Infer medium pace from the venue","Report unknown and show excluded exposure","Assign spin from batting hand"],"B",
    "select count(*)=7 and count(bowling_style)=0 from regulation_balls join player_master on bowler_id=cricsheet_id where league='IPL' and bowler_id='27af6414' and bowling_group='unknown'",
    "No verified type is available for these deliveries.")
judgement("players","What does Player Master country mean for international eligibility?",
    ["Cricket affiliation only","Legal nationality","Proof of eligibility on every date"],"A",
    "select count(*)=0 from eligibility","The release stores eligibility separately from ESPN affiliation.")
judgement("cricsheet","A stumping occurs on a wide. How many legal balls and credited wickets?",
    ["One and one","Zero and zero","Zero and one"],"C",
    "select count(*)>0 from deliveries where wides>0 and wicket_type='stumped' and legal_delivery=0 and bowler_wickets=1",
    "A wide is illegal but a stumping earns credit.")
judgement("cricsheet","Which denominator measures batting strike rate on a sample that includes no-balls?",
    ["Sum of legal deliveries","Sum of balls faced","Count every row including wides"],"B",
    "select count(*)>0 from deliveries where noballs>0 and ball_faced=1 and legal_delivery=0",
    "Balls faced include no-balls and exclude wides.")
judgement("cricsheet","A spell conceded 19 runs on 18 balls without a wicket. What is its bowling average?",
    ["Undefined","19","Zero"],"A","select bowling_average(19,0) is null",
    "There is no dismissal denominator.")
judgement("cricsheet","How should the timed-out dismissal in match 1384429 be counted?",
    ["Charge the striker","Exclude both dismissals on the ball","Count Mathews out without bowler credit for that dismissal"],"C",
    "select is_out and not bowler_credit and slot=2 from dismissals where match_id='1384429' and kind='timed out' and batter_id='896d78ad'",
    "The second dismissal belongs to a player away from the crease.")
judgement("cricsheet","Should standard CricBench T20 phase bands be applied to The Hundred?",
    ["No, use a separate convention","Yes, match_type is T20","Yes, for the first innings only"],"A",
    "select count(*)>0 and count(phase)=0 from regulation_balls where league='The Hundred'",
    "The standard bands assume a nominal 120-ball allocation.")
judgement("cricsheet","When a team bowls no spin in an eligible fully classified innings, what happens to average spin overs per innings?",
    ["Drop the innings","Include it as zero","Impute league average"],"B",
    "select avg(x)=2 from (values(0),(4)) t(x)","All eligible innings belong in the denominator.")
judgement("tracking","How should mph-labelled readings in the trajectory data be handled in a screened kph leaderboard?",
    ["Treat as kph","Silently multiply by 1.609","Exclude and disclose"],"C",
    "select count(*)>0 and count(speed_kmph)=0 from screened_balls where speed_status='mph_unverified'",
    "The unit interpretation remains unverified.")
judgement("tracking","Which input determines how low P3 codes map to over or around the wicket?",
    ["Bowling arm","Batting hand","Shot direction"],"A",
    "select release_side(10,'Left')<>release_side(10,'Right') and release_side(10,NULL) is null",
    "Release side is an interpretation requiring a known bowling arm.")
judgement("tracking","Can leading-blank five-token pitch candidates be pooled with confirmed pitches?",
    ["Yes if the commentary mentions a yorker","Keep them separate","Always fill missing P1 with zero"],"B",
    "select count(*)>0 and count(p5)=0 from balls where layout='leading_blank'",
    "The proposed layout is provisional.")
judgement("tracking","A fixture in the trajectory data has a unique local date and delivery-count candidate. What does that establish?",
    ["Verified player linkage","Guaranteed delivery alignment","A provisional fixture link only"],"C",
    "select count(*)>0 from fixture_candidates","Match-level candidates do not establish delivery identity.")
judgement("auction","A purchase has no individual bid rows. What can we conclude about competition?",
    ["No other team bid","Unknown competition","The player went unsold"],"B",
    "select count(*)>0 from purchases where not has_published_bids",
    "Missing bid evidence is consistent with a purchase.")
judgement("auction","Should 2027 no_recorded_result entries count as confirmed unsold?",
    ["No, preserve the distinct status","Yes, if no buyer","Yes, if no bid rows"],"A",
    "select count(distinct status)=2 from player_seasons where season=2027 and status in ('unsold','no_recorded_result')",
    "The auction records distinguish unpublished results from explicit unsold outcomes.")
judgement("auction","Which role should define historical auction spend by role?",
    ["Current ESPN position","Inferred batting number","Season-specific auction role"],"C",
    "select count(auction_role)>0 from purchases","Use the registration role of the season being measured.")
judgement("auction","Which calculation gives overall purchase spend when some players have multiple bids?",
    ["Sum each bid","Sum final price once per sold or RTM player-season","Sum final prices on every joined bid row"],"B",
    "select count(*)>0 from purchases where published_bid_rows>1",
    "Bid-level joins multiply player-season prices.")
