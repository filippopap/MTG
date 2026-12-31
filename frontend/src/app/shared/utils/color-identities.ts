/** Canonical WUBRG identities, ordered by colour count and familiar faction. */
export const COLOR_IDENTITIES = [
    { label: 'Monocolore', options: [['W', 'Bianco'], ['U', 'Blu'], ['B', 'Nero'], ['R', 'Rosso'], ['G', 'Verde']] },
    { label: 'Due colori · Gilde', options: [['WU', 'Azorius'], ['UB', 'Dimir'], ['BR', 'Rakdos'], ['RG', 'Gruul'], ['WG', 'Selesnya'], ['WB', 'Orzhov'], ['UR', 'Izzet'], ['BG', 'Golgari'], ['WR', 'Boros'], ['UG', 'Simic']] },
    { label: 'Tre colori · Frammenti e clan', options: [['WUB', 'Esper'], ['UBR', 'Grixis'], ['BRG', 'Jund'], ['WRG', 'Naya'], ['WUG', 'Bant'], ['WBG', 'Abzan'], ['WUR', 'Jeskai'], ['UBG', 'Sultai'], ['WBR', 'Mardu'], ['URG', 'Temur']] },
    { label: 'Quattro colori', options: [['WUBR', 'Yore-Tiller · senza verde'], ['UBRG', 'Glint-Eye · senza bianco'], ['WBRG', 'Dune-Brood · senza blu'], ['WURG', 'Ink-Treader · senza nero'], ['WUBG', 'Witch-Maw · senza rosso']] },
    { label: 'Altre identità', options: [['WUBRG', 'Pentacolore'], ['C', 'Incolore']] }
];
export function identityName(value: string): string { return value === 'any' ? 'Qualsiasi identità' : COLOR_IDENTITIES.flatMap(g => g.options).find(([key]) => key === value)?.[1] || value; }
