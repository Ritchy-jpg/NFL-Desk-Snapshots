"""Public NFL references. X handles are navigation aids, never API inputs."""

# nickname, official club site, public X profile, local coverage (suggested)
CLUBS = {
    "ARI": ("Cardinals", "azcardinals", "AZCardinals", "Josh Weinfuss", "joshweinfuss"),
    "ATL": (
        "Falcons",
        "atlantafalcons",
        "AtlantaFalcons",
        "Josh Kendall",
        "JoshTheAthletic",
    ),
    "BAL": ("Ravens", "baltimoreravens", "Ravens", "Jeff Zrebiec", "jeffzrebiec"),
    "BUF": (
        "Bills",
        "buffalobills",
        "BuffaloBills",
        "Alaina Getzenberg",
        "agetzenberg",
    ),
    "CAR": ("Panthers", "panthers", "Panthers", "Joe Person", "josephperson"),
    "CHI": (
        "Bears",
        "chicagobears",
        "ChicagoBears",
        "Courtney Cronin",
        "CourtneyRCronin",
    ),
    "CIN": ("Bengals", "bengals", "Bengals", "Paul Dehner Jr.", "pauldehnerjr"),
    "CLE": ("Browns", "clevelandbrowns", "Browns", "Mary Kay Cabot", "MaryKayCabot"),
    "DAL": ("Cowboys", "dallascowboys", "dallascowboys", "Todd Archer", "toddarcher"),
    "DEN": ("Broncos", "denverbroncos", "Broncos", "Troy Renck", "TroyRenck"),
    "DET": ("Lions", "detroitlions", "Lions", "Dave Birkett", "davebirkett"),
    "GB": ("Packers", "packers", "packers", "Rob Demovsky", "RobDemovsky"),
    "HOU": (
        "Texans",
        "houstontexans",
        "HoustonTexans",
        "Aaron Wilson",
        "AaronWilson_NFL",
    ),
    "IND": ("Colts", "colts", "Colts", "Stephen Holder", "HolderStephen"),
    "JAX": ("Jaguars", "jaguars", "Jaguars", "Michael DiRocco", "ESPNdirocco"),
    "KC": ("Chiefs", "chiefs", "Chiefs", "Adam Teicher", "adamteicher"),
    "LA": ("Rams", "therams", "RamsNFL", "Sarah Barshop", "sarahbarshop"),
    "LAC": ("Chargers", "chargers", "chargers", "Daniel Popper", "danielrpopper"),
    "LV": ("Raiders", "raiders", "Raiders", "Vic Tafur", "VicTafur"),
    "MIA": (
        "Dolphins",
        "miamidolphins",
        "MiamiDolphins",
        "Marcel Louis-Jacques",
        "Marcel_LJ",
    ),
    "MIN": ("Vikings", "vikings", "Vikings", "Kevin Seifert", "SeifertESPN"),
    "NE": ("Patriots", "patriots", "Patriots", "Mike Reiss", "MikeReiss"),
    "NO": ("Saints", "neworleanssaints", "Saints", "Katherine Terrell", "Kat_Terrell"),
    "NYG": ("Giants", "giants", "Giants", "Jordan Raanan", "JordanRaanan"),
    "NYJ": ("Jets", "newyorkjets", "nyjets", "Rich Cimini", "RichCimini"),
    "PHI": ("Eagles", "philadelphiaeagles", "Eagles", "Zach Berman", "ZBerm"),
    "PIT": ("Steelers", "steelers", "steelers", "Brooke Pryor", "bepryor"),
    "SEA": ("Seahawks", "seahawks", "Seahawks", "Brady Henderson", "BradyHenderson"),
    "SF": ("49ers", "49ers", "49ers", "Nick Wagoner", "nwagoner"),
    "TB": ("Buccaneers", "buccaneers", "Buccaneers", "Jenna Laine", "JennaLaineESPN"),
    "TEN": (
        "Titans",
        "tennesseetitans",
        "Titans",
        "Turron Davenport",
        "TDavenport_NFL",
    ),
    "WAS": ("Commanders", "commanders", "Commanders", "John Keim", "john_keim"),
}
DIRECTORY = {
    "Ligue": {"NFL": "NFL", "NFL Football Operations": "NFLFootballOps"},
    "Journalistes NFL": {
        "Ian Rapoport": "RapSheet",
        "Tom Pelissero": "TomPelissero",
        "Adam Schefter": "AdamSchefter",
    },
    "Analyse tactique": {
        "Greg Cosell": "gregcosell",
        "Mina Kimes": "minakimes",
        "Nate Tice": "Nate_Tice",
        "Brandon Thorn": "BrandonThornNFL",
    },
}
FEEDS = {
    "ESPN NFL": "https://www.espn.com/espn/rss/nfl/news",
    "CBS Sports NFL": "https://www.cbssports.com/rss/headlines/nfl/",
}
BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
DEPTH = BASE + "depth_charts/depth_charts_2026.csv.gz"
SOURCES = {
    "injury": BASE + "injuries/injuries_2026.csv",
    "snaps": BASE + "snap_counts/snap_counts_2026.csv",
    "stats": BASE + "stats_player/stats_player_week_2026.csv",
    "roster": BASE + "weekly_rosters/roster_weekly_2026.csv",
    "depth": DEPTH,
    "official": "https://www.nfl.com/inactives/",
}


def site(team):
    return "https://www." + CLUBS[team][1] + ".com"
