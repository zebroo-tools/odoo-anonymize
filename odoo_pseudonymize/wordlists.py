# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Fixed word lists for the generators. Changing them changes the pseudonyms."""

FIRST_NAMES = (
    "Anna", "Ben", "Clara", "David", "Emma", "Felix", "Greta", "Hannes", "Ida",
    "Jonas", "Klara", "Lukas", "Mia", "Noah", "Olivia", "Paul", "Quirin",
    "Rosa", "Simon", "Thea", "Ulrich", "Vera", "Wilhelm", "Xenia", "Yannik",
    "Zoe", "Adrian", "Bettina", "Carsten", "Dora", "Elias", "Frieda", "Georg",
    "Helene", "Igor", "Jana", "Karl", "Lena", "Moritz", "Nora", "Oskar",
    "Pia", "Ralf", "Sophie", "Tobias", "Ute", "Valentin", "Wanda", "Anton",
    "Berit", "Conrad", "Delia", "Erik", "Fiona", "Gustav", "Hilde", "Jakob",
    "Katrin", "Leon", "Marta", "Nils", "Ottilie", "Peter", "Rieke", "Stefan",
    "Tanja", "Uwe", "Viola", "Walter", "Alma", "Bruno", "Celine", "Dirk",
    "Edda", "Florian", "Gisela", "Hugo", "Inga", "Jürgen", "Kerstin", "Lars",
    "Maren", "Niklas", "Olga", "Philipp", "Ronja", "Sven", "Tilda", "Viktor",
    "Wiebke", "Arne", "Britta", "Clemens", "Doris", "Emil", "Franka",
    "Gregor", "Hanna", "Ingo", "Judith", "Kai", "Lotte", "Mats", "Nele",
    "Ole", "Paula", "Rainer", "Silke", "Timo", "Ursula", "Volker", "Wenke",
    "Alexander", "Beate", "Christian", "Daniela", "Erwin", "Franziska",
    "Gerd", "Heike", "Ivo", "Johanna", "Konstantin", "Luisa", "Matthias",
    "Natalie", "Otto", "Petra", "Robert", "Sabine", "Thomas", "Ulla",
    "Vincent", "Wolfgang",
)

LAST_NAMES = (
    "Albers", "Brandt", "Conrads", "Dietz", "Eckert", "Falk", "Gerber",
    "Hahn", "Ilg", "Jansen", "Kessler", "Lange", "Mertens", "Nagel", "Ott",
    "Peters", "Quast", "Roth", "Seidel", "Thiel", "Ulrich", "Vogt", "Winter",
    "Zander", "Arnold", "Bauer", "Claasen", "Dreher", "Engel", "Fuchs",
    "Graf", "Horn", "Imhof", "Jung", "Kraus", "Lindner", "Möller", "Neumann",
    "Olbrich", "Pohl", "Reuter", "Sommer", "Teichmann", "Unger", "Voss",
    "Weber", "Ziegler", "Adler", "Busch", "Christen", "Dorn", "Ebert",
    "Frank", "Götz", "Heller", "Ihle", "Jäger", "Kuhn", "Lorenz", "Marx",
    "Nowak", "Oswald", "Pape", "Riedel", "Schade", "Tews", "Uhl", "Vollmer",
    "Wolff", "Zeller", "Ahrens", "Brenner", "Clausen", "Decker", "Ernst",
    "Fischer", "Gruber", "Hoffmann", "Isele", "Jakobs", "Keller", "Lehmann",
    "Maier", "Nolte", "Opitz", "Petersen", "Rau", "Schuster", "Thomsen",
    "Uhlig", "Vetter", "Wagner", "Zimmer", "Asmus", "Böhm", "Cordes",
    "Döring", "Eggers", "Friedrich", "Gabler", "Haas", "Iversen", "Janke",
    "Koch", "Ludwig", "Martens", "Nickel", "Ostermann", "Pfeiffer", "Rieger",
    "Schmitt", "Tietz", "Urban", "Velten", "Witt", "Zorn", "Becker", "Busse",
    "Dahl", "Eilers", "Fromm", "Geiger", "Hesse", "Kunz", "Lenz", "Marquardt",
    "Nitsche", "Paulsen", "Rohde", "Sauer", "Timm", "Walther", "Wendt",
)

COMPANY_WORDS = (
    "Kestrel", "Ahorn", "Birke", "Condor", "Delta", "Eiche", "Falke",
    "Granit", "Habicht", "Ikarus", "Jade", "Kiefer", "Linde", "Merkur",
    "Nordlicht", "Orion", "Polaris", "Quarz", "Rubin", "Saturn", "Tanne",
    "Ulme", "Vega", "Weide", "Zeder", "Atlas", "Bernstein", "Cobalt",
    "Diamant", "Echo", "Fjord", "Gezeiten", "Horizont", "Iris", "Jaspis",
    "Komet", "Lagune", "Meridian", "Nebel", "Opal", "Pegasus", "Riff",
    "Sirius", "Topas", "Uranus", "Vulkan", "Wega", "Zenit", "Achat",
    "Basalt", "Cirrus", "Dune", "Ebene", "Flint", "Gletscher", "Hafen",
)

STREETS = (
    "Ahornweg", "Birkenallee", "Bahnhofstraße", "Lindenstraße", "Gartenweg",
    "Schulstraße", "Mühlenweg", "Bergstraße", "Kirchplatz", "Am Markt",
    "Feldweg", "Waldstraße", "Rosenstraße", "Hauptstraße", "Dorfstraße",
    "Wiesenweg", "Sonnenhang", "Am Bach", "Eichenweg", "Talstraße",
    "Parkallee", "Uferweg", "Mozartstraße", "Goethestraße", "Schillerplatz",
    "Brunnenweg", "Kastanienallee", "Am Anger", "Hafenstraße", "Ringstraße",
    "Tulpenweg", "Kiefernweg", "Burgstraße", "Am Hang", "Querweg",
    "Neue Straße", "Steinweg", "Weidenweg", "Sternstraße", "Lerchenweg",
)

# (zip, city) pairs; the pair is chosen together so that zip and city match.
ZIP_CITIES = (
    ("10115", "Berlin"), ("20095", "Hamburg"), ("80331", "München"),
    ("50667", "Köln"), ("60311", "Frankfurt am Main"), ("70173", "Stuttgart"),
    ("40213", "Düsseldorf"), ("44135", "Dortmund"), ("45127", "Essen"),
    ("04109", "Leipzig"), ("28195", "Bremen"), ("01067", "Dresden"),
    ("30159", "Hannover"), ("90402", "Nürnberg"), ("47051", "Duisburg"),
    ("44787", "Bochum"), ("42103", "Wuppertal"), ("33602", "Bielefeld"),
    ("53111", "Bonn"), ("48143", "Münster"), ("76133", "Karlsruhe"),
    ("68159", "Mannheim"), ("86150", "Augsburg"), ("65183", "Wiesbaden"),
    ("41061", "Mönchengladbach"), ("38100", "Braunschweig"), ("24103", "Kiel"),
    ("09111", "Chemnitz"), ("06108", "Halle (Saale)"), ("39104", "Magdeburg"),
    ("79098", "Freiburg im Breisgau"), ("23552", "Lübeck"), ("99084", "Erfurt"),
    ("18055", "Rostock"), ("55116", "Mainz"), ("34117", "Kassel"),
    ("66111", "Saarbrücken"), ("93047", "Regensburg"), ("14467", "Potsdam"),
    ("26122", "Oldenburg"), ("49074", "Osnabrück"), ("89073", "Ulm"),
    ("97070", "Würzburg"), ("54290", "Trier"), ("19053", "Schwerin"),
    ("07743", "Jena"), ("37073", "Göttingen"), ("83022", "Rosenheim"),
)
