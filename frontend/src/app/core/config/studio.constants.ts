export const ZONES = { Mazzo: 'Main', Sideboard: 'Sideboard', Comandante: 'Commander', Companion: 'Companion', Maybeboard: 'Maybeboard' };
export const FORMATS = ['Commander', 'Modern', 'Standard', 'Pioneer', 'Pauper', 'Legacy', 'Vintage', 'Brawl', 'Casual'];
export const VIEWS = ['Elenco dettagliato', 'Elenco compatto', 'Griglia', 'Griglia dettagliata'];
export const LAYOUTS: Record<string, string[]> = { view: VIEWS, group: ['Nessuno', 'Default', 'Tipo', 'Sottotipo', 'Mana value', 'Colore', 'Etichetta'], sort: ['Nome', 'Mana value', 'Prezzo', 'Rarità', 'Colore'], direction: ['Crescente', 'Decrescente'] };
export const COLUMNS = ['#0', 'Q.tà', 'Nome', 'Tipo', 'Possedute', 'Cardmarket €', 'Game Changer', 'Foil €', 'Stampa', 'Rarità', 'MV'];
export const TYPES = ['Tutte', 'Creature', 'Artefatti', 'Incantesimi', 'Istantanei', 'Stregonerie', 'Planeswalker', 'Terre', 'Battaglie', 'Altro'];
export const SCOPES = ['Main + Commander', 'Tutte le zone', 'Main', 'Commander', 'Sideboard', 'Companion', 'Maybeboard'];
