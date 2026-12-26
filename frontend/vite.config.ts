import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({plugins:[react()], server:{port:5173,proxy:{'/api':'http://localhost:8000','/workflow':'http://localhost:8000','/workflows':'http://localhost:8000','/doctors':'http://localhost:8000','/patients':'http://localhost:8000','/appointments':'http://localhost:8000','/records':'http://localhost:8000','/notifications':'http://localhost:8000','/health':'http://localhost:8000','/system':'http://localhost:8000','/ws':{target:'ws://localhost:8000',ws:true}}}});
