import { Documents, DocumentView, Page, Section } from '@halfdesk/dashboard';

export function Files() {
  return (
    <Page title="Files" description="Everything the rebuilds made, in this suite’s folder.">
      <Section title="Scenes" description="The .blend, renders, comparison sheet and evidence of each scene.">
        <Documents glob="out/*/*" render={(file) => <DocumentView path={file.path} />} empty="Nothing here yet. Rebuild scene writes the first files." />
      </Section>
      <Section title="Working files" description="Frames, marks, solves and scene scripts from the runs.">
        <Documents glob="work/*" render={(file) => <DocumentView path={file.path} />} empty="No working files yet." />
      </Section>
    </Page>
  );
}
