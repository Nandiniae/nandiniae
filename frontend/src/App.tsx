import { Route, Routes } from 'react-router';
import { LogoutButton } from './auth/LogoutButton';
import MainPage from './main/MainPage';
import Subsites from './main/Subsites';
import NotFound from './small_sites/NotFound';
import WOL from './small_sites/WOL';

function App() {

  return (
    <>
      <Routes>
        <Route path="/" element={<MainPage />} />
        <Route path="subsites" element={<Subsites />} />
        <Route path="wol" element={<WOL />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <LogoutButton />
    </>
  )
}

export default App
