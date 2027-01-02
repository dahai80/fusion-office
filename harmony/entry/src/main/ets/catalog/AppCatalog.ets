export interface AppEntry {
    id: string;
    name: string;
    description: string;
}

// Order matches scripts/build-hap.mjs staging; ids map to rawfile/apps/<id>.
export const APP_CATALOG: AppEntry[] = [
    {
        id: 'documents',
        name: 'Documents',
        description: 'Write and edit rich documents',
    },
    {
        id: 'spreadsheet',
        name: 'Spreadsheet',
        description: 'Tables, formulas and charts',
    },
    {
        id: 'presentation',
        name: 'Presentation',
        description: 'Build slide decks',
    },
    {
        id: 'pdf',
        name: 'PDF Editor',
        description: 'Read, annotate and edit PDFs',
    },
    {
        id: 'pm',
        name: 'Project Management',
        description: 'Boards, tasks and timelines',
    },
];

export function appNameOf(id: string): string {
    for (const app of APP_CATALOG) {
        if (app.id === id) {
            return app.name;
        }
    }
    return id;
}
