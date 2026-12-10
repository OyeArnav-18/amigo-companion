import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from app.agent import DesktopAgent
from app.document_notes import DocumentNotesService
from app.domain import AmigoServiceError
from app.knowledge import KnowledgeService
from app.services import GoalService,KnowledgeLinkService
from app.storage import SqliteDatabase,ConversationStore,DOMAIN_MIGRATIONS


def write_pdf(path,pages):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer=PdfWriter()
    for text in pages:
        page=writer.add_blank_page(width=600,height=800)
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):DictionaryObject({
            NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})})})
        if text:
            stream=DecodedStreamObject();safe=text.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
            stream.set_data(('BT /F1 12 Tf 40 740 Td ('+safe+') Tj ET').encode('ascii'))
            page[NameObject('/Contents')]=writer._add_object(stream)
    with path.open('wb') as output:writer.write(output)
    return path


class DocumentFixture:
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.db=SqliteDatabase(self.root/'amigo.sqlite3',copy_legacy=False)
        self.materials=self.root/'materials';self.materials.mkdir()
        self.knowledge=KnowledgeService(self.db,knowledge_root=self.root/'knowledge',materials_root=self.materials)
        self.service=DocumentNotesService(self.db,self.knowledge)
        self.patcher=patch('app.services.WORKSPACE_DIR',self.materials);self.patcher.start()
        self.source=write_pdf(self.root/'workshop.pdf',['Workshop registration closes on 18 December 2026. Bring a laptop.',
                                                        'The venue is Room 204. The coordinator is Meera.'])
    def tearDown(self):self.patcher.stop();self.temp.cleanup()
    def imported(self,**values):return self.service.import_pdf(self.source,title='AI workshop notes',collection='Winter workshop',**values)


class DocumentNoteTests(DocumentFixture,unittest.TestCase):
    def test_import_keeps_original_and_registers_context_with_readable_page_references(self):
        original=self.source.read_bytes()
        document=self.imported(purpose='Programme preparation',topic_name='AI')
        self.assertEqual(original,self.source.read_bytes())
        copy=self.service.material_path(document['id'])
        self.assertNotEqual(self.source,copy)
        self.assertEqual(original,copy.read_bytes())
        self.assertEqual('PDF Notes/Winter workshop/workshop.pdf',document['relative_path'])
        self.assertEqual('indexed',document['index_status'])
        self.assertIn('Programme preparation',self.service.context_text(document['id']))
        hits=self.service.passages(document['id'],'coordinator')
        self.assertEqual('p. 2',hits[0]['source_locator']);self.assertIn('Meera',hits[0]['body'])
        reopened=DocumentNotesService(SqliteDatabase(self.db.path,copy_legacy=False),self.knowledge)
        self.assertEqual('Winter workshop',reopened.get(document['id'])['collection_label'])

    def test_same_pdf_same_collection_is_idempotent_and_other_event_reuses_copy(self):
        first=self.imported();again=self.imported()
        self.assertEqual(first['id'],again['id'])
        other=self.service.import_pdf(self.source,collection='Another event')
        self.assertNotEqual(first['id'],other['id'])
        self.assertEqual(first['material_id'],other['material_id'])
        self.assertEqual(1,len(list(self.materials.rglob('*.pdf'))))
        self.assertEqual(2,len(self.service.list_notes()))

    def test_link_goal_survives_and_does_not_claim_completed_activity(self):
        goal=GoalService(self.db).create_goal('Learn AI')
        doc=self.imported(link_kind='goal',link_id=goal['id'],topic_name='AI')
        self.assertEqual('Goal: Learn AI',doc['linked_context'])
        self.assertTrue(any(item['id']==goal['id'] for item in self.service.targets()))
        with self.db.connection() as connection:
            self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM activities').fetchone()[0])
            self.assertEqual(1,connection.execute('SELECT COUNT(*) FROM goal_topics').fetchone()[0])

    def test_connects_pdf_to_project_hub(self):
        from app.features import ProjectService
        project=ProjectService(self.db).create_project('College programme')
        doc=self.imported(link_kind='project',link_id=project['id'])
        with self.db.connection() as connection:
            linked=connection.execute('SELECT material_id FROM project_materials WHERE project_id=?',(project['id'],)).fetchone()
        self.assertEqual(doc['material_id'],linked[0])

    def test_context_update_changes_label_and_keeps_pdf_copy(self):
        doc=self.imported();path=self.service.material_path(doc['id'])
        changed=self.service.update(doc['id'],title='Workshop handout',topic_name='Programming',collection='College fest',purpose='Bring this to the session')
        self.assertEqual('College fest',changed['collection_label']);self.assertEqual(path,self.service.material_path(doc['id']))
        self.assertIn('Bring this',self.service.context_text(doc['id']))

    def test_unreadable_pdf_is_saved_with_honest_status(self):
        blank=write_pdf(self.root/'scanned.pdf',[''])
        document=self.service.import_pdf(blank)
        self.assertEqual('failed',document['index_status'])
        self.assertTrue(self.service.material_path(document['id']).exists())
        with self.assertRaises(AmigoServiceError):self.service.passages(document['id'])
        self.assertIn('saved',self.service.preview(document['id']).lower())

    def test_retrieval_never_leaks_a_different_pdf_or_markdown_note(self):
        doc=self.imported()
        other=write_pdf(self.root/'private.pdf',['Confidential coordinator code: ZEBRA900.'])
        self.service.import_pdf(other,collection='Separate')
        self.knowledge.save_note('Other notes','General','Coordinator private PIN is SECRET42.')
        results=self.service.passages(doc['id'],'coordinator')
        self.assertTrue(results)
        self.assertTrue(all(item['material_id']==doc['material_id'] for item in results))
        self.assertNotIn('ZEBRA900',str(results));self.assertNotIn('SECRET42',str(results))

    def test_context_persists_per_chat_and_new_chat_does_not_erase_old_context(self):
        doc=self.imported();store=ConversationStore(self.db.path);old=store.current_conversation_id
        self.service.set_chat_context(old,doc['id'])
        new=store.start_conversation();self.service.set_chat_context(new,None)
        self.assertEqual(doc['id'],self.service.chat_context(old));self.assertIsNone(self.service.chat_context(new))
        self.service.set_chat_context(old,None);self.assertIsNone(self.service.chat_context(old))

    def test_unknown_link_or_non_pdf_does_not_create_records(self):
        with self.assertRaises(AmigoServiceError):self.imported(link_kind='event',link_id='missing')
        with self.assertRaises(AmigoServiceError):self.service.import_pdf(self.root/'file.txt')
        self.assertEqual([],self.service.list_notes())
        self.assertEqual([],list(self.materials.rglob('*.pdf')))

    def test_import_subfolder_cannot_escape_managed_root(self):
        for subfolder in ('../outside','C:/outside','/outside'):
            with self.assertRaises(AmigoServiceError):KnowledgeLinkService(self.db).import_material(self.source,['General'],subfolder=subfolder)
        self.assertFalse((self.root/'outside').exists())

    def test_selected_context_handles_followup_and_never_routes_to_cleanup(self):
        doc=self.imported();agent=DesktopAgent(knowledge_service=self.knowledge);agent.stage=2
        agent.set_document_context(doc['id'])
        agent.cleanup_session.handle=Mock(side_effect=AssertionError('Document questions cannot scan files'))
        captured=[]
        def model(messages,**kwargs):captured.append((messages,kwargs));return {'message':{'content':'Room 204 [S1].'}}
        agent._ollama_chat=model
        answer=agent.respond('Where is it?', [{'role':'user','content':'Tell me about the workshop'}])
        self.assertIn('Room 204',answer);self.assertIn('p. 2',answer)
        self.assertIn('Winter workshop',str(captured));self.assertIn('Tell me about the workshop',str(captured))
        self.assertFalse(captured[0][1]['with_tools'])
        agent.respond('Do the notes say to delete duplicate downloads?',[])
        self.assertEqual(2,len(captured))
        agent.respond('back to general chat',[]);self.assertIsNone(agent.document_context_id)

    def test_named_event_is_found_and_context_clear_and_reset_work(self):
        doc=self.imported();agent=DesktopAgent(knowledge_service=self.knowledge)
        agent._ollama_chat=Mock(return_value={'message':{'content':'Bring a laptop [S1].'}})
        agent.respond('What do my Winter workshop notes say to bring?',[])
        self.assertEqual(doc['id'],agent.document_context_id)
        agent.reset_conversation();self.assertIsNone(agent.document_context_id)

    def test_explicit_scan_bypasses_selected_pdf_but_preserves_its_context(self):
        doc=self.imported();agent=DesktopAgent(knowledge_service=self.knowledge);agent.stage=2
        agent.set_document_context(doc['id'])
        agent.cleanup_session.handle=Mock(return_value='Scan ready. Open Review cleanup.')
        agent._ollama_chat=Mock(side_effect=AssertionError('A folder scan must not ask the language model'))
        self.assertIn('Review cleanup',agent.respond('Scan Downloads for duplicates',[]))
        agent.cleanup_session.handle.assert_called_once()
        self.assertEqual(doc['id'],agent.document_context_id)

    def test_open_folder_bypasses_selected_pdf(self):
        doc=self.imported();agent=DesktopAgent(knowledge_service=self.knowledge);agent.stage=2
        agent.set_document_context(doc['id'])
        agent._ollama_chat=Mock(side_effect=AssertionError('Opening a folder must not ask the language model'))
        with patch('app.personal_files.find_personal_items',return_value={'matches':[{'path':str(self.root),'type':'folder','score':100}]}), patch('app.personal_files.open_personal_item',return_value='Opened demo folder.') as opened:
            self.assertEqual('Opened demo folder.',agent.respond('open folder AMIGO Demo on Desktop',[]))
            opened.assert_called_once_with(str(self.root))

    def test_ambiguous_event_asks_which_pdf_and_keeps_original_question(self):
        first=self.imported()
        other=write_pdf(self.root/'schedule.pdf',['Workshop schedule: starts at 10am.'])
        self.service.import_pdf(other,collection='Winter workshop',title='Schedule')
        agent=DesktopAgent(knowledge_service=self.knowledge)
        model=Mock(return_value={'message':{'content':'Bring a laptop [S1].'}});agent._ollama_chat=model
        answer=agent.respond('What do Winter workshop notes say to bring?',[])
        self.assertIn('Which PDF',answer);model.assert_not_called()
        answer=agent.respond('AI workshop notes',[])
        self.assertEqual(first['id'],agent.document_context_id);self.assertIn('say to bring',str(model.call_args))

    def test_named_pdf_switches_context_without_requiring_a_manual_clear(self):
        first=self.imported()
        second=self.service.import_pdf(write_pdf(self.root/'lab.pdf',['Lab venue is Room 510.']),title='Lab instructions',collection='Lab activity')
        agent=DesktopAgent(knowledge_service=self.knowledge);agent.set_document_context(first['id'])
        model=Mock(return_value={'message':{'content':'Room 510 [S1].'}});agent._ollama_chat=model
        agent.respond('What do my Lab instructions notes say about the venue?',[])
        self.assertEqual(second['id'],agent.document_context_id)
        self.assertNotIn('Room 204',str(model.call_args))

    def test_schema_nine_upgrade_preserves_goals_notes_chats(self):
        oldpath=self.root/'old.sqlite3'
        old={v:sql for v,sql in DOMAIN_MIGRATIONS.items() if v<=9}
        with patch.dict(DOMAIN_MIGRATIONS,old,clear=True):
            database=SqliteDatabase(oldpath,copy_legacy=False)
            goal=GoalService(database).create_goal('Preserved goal')
            store=ConversationStore(oldpath);store.add_message('user','Keep my chat')
        upgraded=SqliteDatabase(oldpath,copy_legacy=False)
        self.assertEqual('Preserved goal',GoalService(upgraded).get_goal(goal['id'])['title'])
        with upgraded.connection() as connection:
            self.assertEqual(12,connection.execute('PRAGMA user_version').fetchone()[0])
            self.assertEqual('Keep my chat',connection.execute('SELECT content FROM messages').fetchone()[0])
            self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM document_notes').fetchone()[0])


class DocumentNoteUiTests(DocumentFixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def panel(self):
        from app.product_ui import KnowledgeLibraryPanel
        with patch('app.product_ui.KnowledgeService',return_value=self.knowledge):return KnowledgeLibraryPanel(self.db)

    def test_pdf_entry_shows_readonly_preview_and_emits_specific_chat_context(self):
        doc=self.imported();panel=self.panel();panel._refresh_notes('pdf:'+doc['id'])
        self.assertTrue(panel.add_pdf_button.isEnabled());self.assertEqual(panel.pdf_page,panel.note_editor_stack.currentWidget())
        self.assertTrue(panel.pdf_preview.isReadOnly());self.assertIn('Room 204',panel.pdf_preview.toPlainText())
        self.assertIn('Winter workshop',panel.pdf_context.text())
        chosen=[];panel.documentAskRequested.connect(lambda document,prompt:chosen.append((document,prompt)))
        panel.use_pdf_button.click();self.assertEqual([(doc['id'],'')],chosen)
        self.assertFalse(panel._save_note());self.assertEqual([],self.knowledge.list_notes())
        panel.deleteLater();self.app.processEvents()

    def test_hub_material_opens_pdf_notes_with_practice_controls(self):
        doc=self.imported();panel=self.panel()
        panel.open_search_result('material',doc['material_id'])
        self.assertEqual(1,panel.tabs.currentIndex())
        self.assertEqual(doc['id'],panel._document_id)
        self.assertTrue(panel.practice_pdf_button.isEnabled())
        panel.deleteLater();self.app.processEvents()

    def test_switching_to_pdf_saves_typed_draft_and_does_not_overwrite_pdf(self):
        from PySide6.QtWidgets import QMessageBox
        doc=self.imported();panel=self.panel()
        panel._new_note();panel.note_title.setText('My typed note');panel.note_content.setPlainText('Remember the activity.')
        self.assertTrue(panel._note_dirty)
        with patch('app.document_notes_ui.QMessageBox.question',return_value=QMessageBox.StandardButton.Save):
            panel._refresh_notes('pdf:'+doc['id']);panel.note_list.setCurrentItem(panel.note_list.currentItem())
            panel._load_selected_note(panel.note_list.currentItem(),None)
        self.assertEqual('Remember the activity.',self.knowledge.read_note(panel._note_id or self.knowledge.list_notes()[0]['id'])['content'])
        self.assertEqual(doc['id'],panel._document_id);self.assertEqual(doc['id'],self.service.list_notes()[0]['id'])
        panel.deleteLater();self.app.processEvents()

    def test_scan_only_pdf_disables_question_actions(self):
        doc=self.service.import_pdf(write_pdf(self.root/'blank.pdf',['']))
        panel=self.panel();panel._refresh_notes('pdf:'+doc['id'])
        self.assertFalse(panel.use_pdf_button.isEnabled());self.assertFalse(panel.ask_pdf_button.isEnabled())
        self.assertIn('unavailable',panel.pdf_state.text().lower())
        panel.deleteLater();self.app.processEvents()

    def test_long_pdf_title_leaves_room_for_preview_and_compact_actions(self):
        title=('UNIT I Structures Unions Data Structures and Algorithms '*4)[:195]
        doc=self.service.import_pdf(self.source,title=title,collection='Semester',topic_name='Data structures')
        panel=self.panel();panel._refresh_notes('pdf:'+doc['id']);panel.tabs.setCurrentIndex(1)
        panel.resize(650,450);panel.show();self.app.processEvents()
        self.assertEqual(30,panel.pdf_heading.height());self.assertEqual(title,panel.pdf_heading.toolTip())
        self.assertGreaterEqual(panel.pdf_preview.height(),110)
        self.assertEqual(0,panel.note_list.horizontalScrollBar().maximum())
        self.assertTrue(panel.pdf_details.isHidden());self.assertTrue(panel.ask_pdf_button.isHidden())
        self.assertTrue(panel.pdf_more_button.isVisible());self.assertTrue(panel.practice_pdf_button.isVisible())
        self.assertLess(panel.practice_pdf_button.mapTo(panel,panel.practice_pdf_button.rect().bottomRight()).y(),panel.height())
        panel.close();panel.deleteLater();self.app.processEvents()


class DocumentChatWindowTests(DocumentFixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_attach_clear_new_chat_and_history_restore_visible_scope(self):
        from PySide6.QtWidgets import QDialog
        from app.ui import MainWindow
        doc=self.imported()
        with patch('app.ui.APP_DATA_DIR',self.root),patch('app.ui.PROJECT_ROOT',self.root),patch.object(MainWindow,'_check_status'),patch('app.ui.WAKE_WORD_ENABLED',False):
            window=MainWindow(self.db)
            window.agent.knowledge_service=self.knowledge
            window.show_and_focus();self.app.processEvents()
            old=window.store.current_conversation_id
            window._ask_document_notes(doc['id'],'')
            self.assertEqual(doc['id'],window.agent.document_context_id)
            self.assertFalse(window.document_context_row.isHidden())
            self.assertIn('Winter workshop',window.document_context_label.text())
            with patch('app.practice_ui.run_practice') as practice, patch('app.ui.AgentWorker') as model:
                window.input_box.setPlainText('help me generate viva questions')
                window.send_message()
                practice.assert_called_once()
                self.assertEqual('viva',practice.call_args.kwargs['mode'])
                self.assertEqual(('material',doc['material_id']),practice.call_args.kwargs['selected'])
                model.assert_not_called()
            window.store.add_message('user','Where is the workshop?')
            window.new_conversation()
            self.assertTrue(window.document_context_row.isHidden())
            self.assertIsNone(window.agent.document_context_id)
            self.assertEqual(doc['id'],self.service.chat_context(old))
            dialog=Mock();dialog.exec.return_value=QDialog.DialogCode.Accepted;dialog.selected_conversation_id=old
            with patch('app.ui.HistoryDialog',return_value=dialog):window.open_history()
            self.assertEqual(doc['id'],window.agent.document_context_id)
            self.assertFalse(window.document_context_row.isHidden())
            window.clear_document_context_button.click()
            self.assertIsNone(window.agent.document_context_id);self.assertIsNone(self.service.chat_context(old))
            window._quitting=True;window.close();window.deleteLater();self.app.processEvents()
