'use client';

import React, { createContext, startTransition, useContext, useEffect, useState } from 'react';

const LanguageContext = createContext({
    language: 'en',
    setLanguage: () => { },
    toggleLanguage: () => { }
});

export { LanguageContext };

export function LanguageProvider({ children }) {
    const [language, setLanguage] = useState('en'); // Default to en as requested by UI/UX Pro Max

    // Persistent storage (optional, but good for UX)
    useEffect(() => {
        const savedLang = localStorage.getItem('language');
        if (savedLang) {
            startTransition(() => {
                setLanguage(savedLang);
            });
        }
    }, []);

    const toggleLanguage = () => {
        const newLang = language === 'en' ? 'zh' : 'en';
        setLanguage(newLang);
        localStorage.setItem('language', newLang);
    };

    return (
        <LanguageContext.Provider value={{ language, setLanguage, toggleLanguage }}>
            {children}
        </LanguageContext.Provider>
    );
}

export function useLanguage() {
    const context = useContext(LanguageContext);
    if (context === undefined) {
        // Fallback to default if somehow the provider is missed, but keep the error alert in dev
        console.warn('useLanguage was used without a LanguageProvider, falling back to default.');
        return {
            language: 'en',
            setLanguage: () => { },
            toggleLanguage: () => { }
        };
    }
    return context;
}
