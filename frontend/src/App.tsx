import { Link, Route, Routes } from 'react-router';
import { LogoutButton } from './auth/LogoutButton';
import MainPage from './main/MainPage';
import Subsites from './main/Subsites';
import WOL from './small_sites/WOL';

function App() {

  return (
    <>
      <Routes>
        <Route path="/" element={<MainPage />} />
        <Route path="subsites" element={<Subsites />} />
        <Route path="wol" element={<WOL />} />
        <Route path="*"
          element={
            <div className="panel">
              <h1>404</h1>
              <h2>Page not found</h2>
              <p>That page doesn't exist. <Link to="/">Go to the start page</Link>.</p>
            </div>
          }
        />
      </Routes>
      <LogoutButton />
    </>
  )
}

export default App
