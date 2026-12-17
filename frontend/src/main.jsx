import './styles.css'
import { AccountProvider } from './account/Account.jsx'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { Catalogue } from './Resource.jsx'
import { readCatalogue } from './api.js'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <Catalogue.Provider value={readCatalogue}>
      <AccountProvider><App /></AccountProvider>
    </Catalogue.Provider>
  </BrowserRouter>,
)
