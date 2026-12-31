import { TemplateRef } from '@angular/core';
export interface MenuItem {
    label: string;
    run?: () => any;
    children?: MenuItem[];
    disabled?: boolean;
    danger?: boolean;
}
export interface Field {
    key: string;
    label: string;
    type?: 'text' | 'number' | 'select' | 'checkbox' | 'textarea' | 'password';
    autocomplete?: string;
    values?: string[];
    min?: number;
    max?: number;
}
export interface Dialog {
    sequence?: any[];
    title: string;
    kind: 'template' | 'form' | 'detail';
    template?: TemplateRef<any>;
    data?: any;
    fields?: Field[];
    submit?: (v: any) => any;
    submitLabel?: string;
}
