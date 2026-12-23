import '@fontsource/space-grotesk/500.css';
import '@fontsource/space-grotesk/600.css';
import '@fontsource/space-grotesk/700.css';
import '@fontsource/space-mono/400.css';
import '@fontsource/space-mono/700.css';
import { mount } from 'svelte';
import './fonts.css';
import App from './App.svelte';
import './app.css';

mount(App, { target: document.getElementById('app')! });
