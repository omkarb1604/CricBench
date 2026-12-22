"""Normalize the verified snapshot once per connection, never per delivery."""

IPL_REVIEWS = {
    "21d4e29b": ("Right Arm Medium Fast", "Navdeep Saini"),
    "26989d80": ("Right Arm Medium", "Shashank Singh"),
    "85ec8e33": ("Right Arm Off Spin", "Shreyas Iyer"),
    "752f7486": ("Right Arm Leg Spin", "Ishan Kishan"),
    "d2c2b2d5": ("Right Arm Off Spin", "Sachin Tendulkar"),
}
REVIEWS = {
    **IPL_REVIEWS,
    "bd77eb62": ("Right Arm Off Spin", "Andrew Symonds"),
    "fb2d1dda": ("Right Arm Off Spin", "Nitish Rana"),
    "7d3937ed": ("Right Arm Medium", "Dominic Thornely"),
    "271f83cd": ("Right Arm Off Spin", "Suryakumar Yadav"),
    "56b93d46": ("Right Arm Medium", "Beau Webster"),
    "fa433be6": ("Right Arm Leg Spin", "Marnus Labuschagne"),
    "1747ea18": ("Right Arm Off Spin", "Dipendra Singh Airee"),
    "556302a7": ("Right Arm Medium", "Sean Ervine"),
    "9e707e02": ("Right Arm Off Spin", "Kiran Carlson"),
}
SPIN = {
    "Right-arm offbreak": "Right Arm Off Spin",
    "Slow left-arm orthodox": "Left Arm Orthodox",
    "Left-arm wrist-spin": "Left Arm Chinaman",
    "Legbreak": "Right Arm Leg Spin",
    "Legbreak googly": "Right Arm Leg Spin",
}
PACE = {side+"-arm "+speed: side+" Arm "+speed.replace("-", " ").title()
        for side in ("Left", "Right")
        for speed in ("fast", "medium", "fast-medium", "medium-fast", "slow-medium")}
STYLES = {**SPIN, **PACE}
STYLES.update({v:v for v in STYLES.values()})


def classify(pid, arm, style):
    if pid in REVIEWS:
        style, source = REVIEWS[pid][0], "reviewed master"
    else:
        source = "player master" if style else None
    types = {STYLES.get(x.strip()) for x in (style or "").split("/")}
    families = {"spin" if x in SPIN.values() else "pace" for x in types if x}
    arms = {x.split()[0] for x in types if x}
    if pid in REVIEWS or not arm or len(arms)>1:
        arm = "Both" if len(arms)>1 else next(iter(arms), arm)
    family = ("mixed" if len(families)>1 else "unknown" if None in types
              else next(iter(families)))
    return pid, arm, family, next(iter(types)) if len(types)==1 else None, source


def install_master(db):
    db.execute("""create temp table bowling_profiles(
        player_id varchar primary key, arm varchar, family varchar,
        subtype varchar, evidence varchar)""")
    rows = db.execute("select cricsheet_id,bowling_arm,bowling_style from player_master").fetchall()
    if rows:
        columns = list(zip(*(classify(*row) for row in rows)))
        db.execute("""insert into bowling_profiles select unnest(?),unnest(?),
                      unnest(?),unnest(?),unnest(?)""", columns)
    db.execute("""
        create temp table player_master as
        select p.* replace (b.arm as bowling_arm), p.bowling_arm as recorded_bowling_arm,
               b.family as bowling_family, b.subtype as bowling_subtype,
               b.evidence as bowling_source
        from player_master p join bowling_profiles b on p.cricsheet_id=b.player_id;
        create temp view players_today as
        select *,age_on(birth_date,current_date) as age_years from player_master
    """)
