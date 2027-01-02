const line = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;

export const ICONS = {
	refresh: line('<path d="M20 12a8 8 0 1 1-2.3-5.6M20 3v4.5h-4.5"/>'),
	pause: line('<path d="M9 5v14M15 5v14"/>'),
	resume: line('<path d="M8 5l11 7-11 7z"/>'),
	target: line('<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4"/><path d="M12 12h.01"/>'),
	bell: line('<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4"/>'),
	gear: line('<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.8 2.8M16.2 16.2L19 19M5 19l2.8-2.8M16.2 7.8L19 5"/>'),
};
