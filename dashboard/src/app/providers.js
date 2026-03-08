'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';

import { LanguageProvider } from '../context/LanguageContext';

function makeQueryClient() {
    return new QueryClient({
        defaultOptions: {
            queries: {
                // With SSR, we usually want to set some default staleTime
                // above 0 to avoid refetching immediately on the client
                staleTime: 1000 * 60 * 5,
            },
        },
    });
}

let browserQueryClient = undefined;

function getQueryClient() {
    if (typeof window === 'undefined') {
        // Server: always make a new query client
        return makeQueryClient();
    } else {
        // Browser: make a new query client if we don't already have one
        // This is very important! so we don't re-make a new client if React
        // suspends during the initial render.
        if (!browserQueryClient) browserQueryClient = makeQueryClient();
        return browserQueryClient;
    }
}

export default function Providers({ children }) {
    // NOTE: Avoid useState for the client itself when using SSR to ensure it's available early
    // and doesn't get re-created if the component re-renders.
    const [queryClient] = useState(() => getQueryClient());

    return (
        <QueryClientProvider client={queryClient}>
            <LanguageProvider>
                {children}
            </LanguageProvider>
        </QueryClientProvider>
    );
}
