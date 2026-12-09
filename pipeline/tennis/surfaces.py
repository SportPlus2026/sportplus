"""Superficie dei tornei (ESPN non la dà): parole chiave nel nome del torneo, poi la sede.
Predefinito: cemento. Le eccezioni note (stesso posto, superficie diversa) sono scritte prima."""
import unicodedata

def _f(s):
    return unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()

# nome (o sede) che contiene… → superficie. Prima le eccezioni.
RULES = [
    ('unicredit firenze open', 'hard'), ('oeiras 1 jamor indoor', 'hard'), ('oeiras 2 jamor indoor', 'hard'),
    ('antalya open', 'hard'), ('atik antalya', 'hard'), ('chicago fall', 'hard'), ('6eme sens', 'hard'), ('porsche', 'clay'), ('tampico', 'hard'),
    # erba
    ('wimbledon', 'grass'), ('hsbc championships', 'grass'), ('cinch championships', 'grass'), ('nottingham', 'grass'),
    ('eastbourne', 'grass'), ('birmingham', 'grass'), ('libema', 'grass'), ('hertogenbosch', 'grass'), ('noventi', 'grass'),
    ('terra wortmann', 'grass'), ('halle', 'grass'), ('bad homburg', 'grass'), ('mallorca', 'grass'), ('ilkley', 'grass'),
    ('hall of fame', 'grass'), ('newport', 'grass'), ('bett1', 'grass'), ('berlin', 'grass'), ('mercedes cup', 'grass'),
    ('stuttgart open', 'grass'), ('veneto open', 'grass'), ('gaiba', 'grass'),
    # terra
    ('french open', 'clay'), ('roland', 'clay'), ('monte-carlo', 'clay'), ('mutua madrid', 'clay'), ('internazionali bnl', 'clay'),
    ('barcelona', 'clay'), ('estoril', 'clay'), ('bmw open', 'clay'), ('munich', 'clay'), ('geneva', 'clay'), ('parc auvergne', 'clay'),
    ('hamburg', 'clay'), ('kitzbuhel', 'clay'), ('gstaad', 'clay'), ('nordea', 'clay'), ('bastad', 'clay'),
    ('umag', 'clay'), ('argentina open', 'clay'), ('buenos aires', 'clay'), ('rio open', 'clay'), ('chile', 'clay'), ('santiago, chile', 'clay'),
    ('cordoba', 'clay'), ('houston', 'clay'), ('clay court', 'clay'), ('hassan', 'clay'), ('marrakech', 'clay'), ('serbia open', 'clay'),
    ('belgrade', 'clay'), ('srpska', 'clay'), ('sardegna', 'clay'), ('cagliari', 'clay'), ('emilia-romagna', 'clay'), ('parma', 'clay'),
    ('tiriac', 'clay'), ('bucharest', 'clay'), ('hungarian grand prix', 'clay'), ('budapest', 'clay'), ('palermo', 'clay'),
    ('prague open', 'clay'), ('lalla meryem', 'clay'), ('rabat', 'clay'), ('charleston', 'clay'), ('volvo car open', 'clay'),
    ('strasbourg', 'clay'), ('atv bancomat', 'clay'), ('colsanitas', 'clay'), ('bogota', 'clay'), ('copa oster', 'clay'),
    ('cali open', 'clay'), ('bol', 'clay'), ('makarska', 'clay'), ('catalonia', 'clay'), ('reus', 'clay'), ('solgirones', 'clay'),
    ('bisbal', 'clay'), ('valencia', 'clay'), ('grado', 'clay'), ('tolentino', 'clay'), ('rovereto', 'clay'), ('brescia', 'clay'),
    ('firenze ladies', 'clay'), ('iasi', 'clay'), ('warsaw', 'clay'), ('polish open', 'clay'), ('poland open', 'clay'), ('gdynia', 'clay'),
    ('saint-malo', 'clay'), ('contrexeville', 'clay'), ('grand est', 'clay'), ('trophee clarins', 'clay'), ('lausanne', 'clay'),
    ('montreux', 'clay'), ('caldas da rainha', 'clay'), ('figueira', 'clay'), ('jamor ladies', 'clay'), ('oeiras open', 'clay'),
    ('puglie', 'clay'), ('bari', 'clay'), ('napoli', 'clay'), ('naples', 'clay'), ('calabria', 'clay'), ('rende', 'clay'),
    ('eugenio fontana', 'clay'), ('modena', 'clay'), ('bolivia', 'clay'), ('montevideo', 'clay'), ('florianopolis', 'clay'),
    ('rio ladies', 'clay'), ('rio de janeiro', 'clay'), ('lp open', 'clay'), ('colina', 'clay'), ('istanbul open', 'clay'),
    ('tennis championship istanbul', 'clay'), ('megasaray', 'clay'), ('samsun', 'clay'), ('san sebastian', 'clay'),
    ('andalucia', 'clay'), ('marbella', 'clay'), ('villa de madrid', 'clay'), ('portoroz', 'clay'), ('dubrovnik', 'clay'),
    ('targu mures', 'clay'), ('axeria', 'clay'), ('creand', 'clay'), ('andorra', 'clay'), ('sp open', 'hard'),
    ('kia open', 'clay'), ('barranquilla', 'clay'), ('engie open', 'clay'), ('bucuresti', 'clay'),
]


def surface(name, venue=''):
    n, v = _f(name), _f(venue)
    for key, s in RULES:
        if key in n:
            return s
    for key, s in RULES:
        if key in v:
            return s
    return 'hard'
