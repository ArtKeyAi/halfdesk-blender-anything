import { EyeIcon, FolderIcon, HomeIcon, Pages, RunPanel, SettingsIcon, SlidersIcon, StatusDot, useApprovals } from '@halfdesk/dashboard';
import { useState } from 'react';
import { Files } from './pages/Files';
import { Refine } from './pages/Refine';
import { Scenes } from './pages/Scenes';
import { Settings } from './pages/Settings';
import { Viewer } from './pages/Viewer';

export default function App() {
  const [scene, setScene] = useState<string | null>(null);
  const waiting = (useApprovals().data?.length ?? 0) > 0;
  return (
    <>
      <Pages
        layout="sidebar"
        header={{ title: 'Blender Anything' }}
        pages={[
          { id: 'scenes', title: 'Scenes', icon: <HomeIcon />, content: <Scenes onOpen={setScene} />, badge: waiting ? <StatusDot tone="waiting" /> : undefined },
          { id: 'viewer', title: 'Viewer', icon: <EyeIcon />, content: <Viewer chosen={scene} onChoose={setScene} /> },
          { id: 'refine', title: 'Refine', icon: <SlidersIcon />, content: <Refine chosen={scene} onChoose={setScene} /> },
          { id: 'files', title: 'Files', icon: <FolderIcon />, content: <Files /> },
          { id: 'settings', title: 'Settings', icon: <SettingsIcon />, group: 'secondary', content: <Settings /> },
        ]}
      />
      <RunPanel labels={{ 'sample-scene': 'Building the sample scene', 'make-view': 'Rendering the comparison and the 3D view' }} />
    </>
  );
}
