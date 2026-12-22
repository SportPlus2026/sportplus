"""Competizioni di calcio seguite (sigle ESPN). Dati completi = tiri, angoli, cartellini,
formazioni e statistiche dei giocatori; per le altre restano gol e risultato."""

LEAGUES = {
    # Italia
    'ita.1': 'Serie A', 'ita.2': 'Serie B', 'ita.coppa_italia': 'Coppa Italia', 'ita.super_cup': 'Supercoppa Italiana',
    # Inghilterra
    'eng.1': 'Premier League', 'eng.2': 'Championship', 'eng.3': 'League One', 'eng.4': 'League Two',
    'eng.fa': 'FA Cup', 'eng.league_cup': 'Carabao Cup', 'eng.charity': 'Community Shield',
    # Spagna, Germania, Francia
    'esp.1': 'LaLiga', 'esp.2': 'LaLiga 2', 'esp.copa_del_rey': 'Copa del Rey', 'esp.super_cup': 'Supercopa de España',
    'ger.1': 'Bundesliga', 'ger.2': '2. Bundesliga', 'ger.dfb_pokal': 'Coppa di Germania', 'ger.super_cup': 'Supercoppa di Germania',
    'fra.1': 'Ligue 1', 'fra.2': 'Ligue 2', 'fra.coupe_de_france': 'Coppa di Francia', 'fra.super_cup': 'Supercoppa di Francia',
    # resto d'Europa
    'ned.1': 'Eredivisie', 'ned.2': 'Eerste Divisie', 'ned.cup': 'Coppa d’Olanda',
    'por.1': 'Primeira Liga', 'por.taca.portugal': 'Coppa di Portogallo', 'bel.1': 'Pro League (Belgio)',
    'tur.1': 'Süper Lig', 'gre.1': 'Super League (Grecia)', 'sco.1': 'Premiership (Scozia)', 'sco.2': 'Championship (Scozia)',
    'aut.1': 'Bundesliga (Austria)', 'sui.1': 'Super League (Svizzera)', 'den.1': 'Superliga (Danimarca)',
    'nor.1': 'Eliteserien', 'swe.1': 'Allsvenskan', 'rus.1': 'Premier League (Russia)', 'rou.1': 'Liga 1 (Romania)', 
    # coppe europee e nazionali
    'uefa.champions': 'Champions League', 'uefa.europa': 'Europa League', 'uefa.europa.conf': 'Conference League', 'uefa.super_cup': 'Supercoppa UEFA',
    'uefa.nations': 'Nations League', 'fifa.worldq.uefa': 'Qualificazioni Mondiali (UEFA)', 'uefa.euro': 'Europei',
    'fifa.world': 'Mondiali', 'fifa.friendly': 'Amichevoli nazionali', 'fifa.cwc': 'Mondiale per club',
    # Americhe
    'bra.1': 'Brasileirão', 'bra.2': 'Brasileirão B', 'bra.copa_do_brazil': 'Copa do Brasil', 'arg.1': 'Liga Profesional (Argentina)',
    'arg.2': 'Primera Nacional', 'arg.copa': 'Copa Argentina', 'chi.1': 'Primera (Cile)', 'col.1': 'Primera A (Colombia)', 'par.1': 'Primera (Paraguay)',
    'ecu.1': 'LigaPro (Ecuador)', 'per.1': 'Liga 1 (Perù)', 'bol.1': 'Primera (Bolivia)', 'uru.1': 'Primera (Uruguay)',
    'mex.1': 'Liga MX', 'usa.1': 'MLS', 'conmebol.libertadores': 'Copa Libertadores', 'conmebol.sudamericana': 'Copa Sudamericana',
    'concacaf.champions': 'Champions Cup CONCACAF',
    # Asia, Africa, Oceania
    'jpn.1': 'J1 League', 'ksa.1': 'Saudi Pro League', 'aus.1': 'A-League', 'ind.1': 'Indian Super League', 'chn.1': 'Chinese Super League',
    'rsa.1': 'Premiership (Sudafrica)', 'afc.champions': 'AFC Champions League Elite', 'afc.cup': 'AFC Champions League Two',
    'caf.champions': 'CAF Champions League', 'caf.confed': 'CAF Confederation Cup',
}

# Paese / zona per raggruppare nell'app
AREA = {k: ('Italia' if k.startswith('ita') else 'Inghilterra' if k.startswith('eng') else 'Spagna' if k.startswith('esp') else
            'Germania' if k.startswith('ger') else 'Francia' if k.startswith('fra') else 'Europa' if k.startswith(('uefa', 'fifa')) else
            'Sudamerica' if k.startswith(('bra', 'arg', 'chi', 'col', 'par', 'ecu', 'per', 'bol', 'uru', 'conmebol')) else
            'Nord America' if k.startswith(('mex', 'usa', 'concacaf')) else
            'Asia, Africa e Oceania' if k.startswith(('jpn', 'ksa', 'aus', 'ind', 'chn', 'kor', 'rsa', 'afc', 'caf')) else 'Resto d’Europa')
        for k in LEAGUES}
