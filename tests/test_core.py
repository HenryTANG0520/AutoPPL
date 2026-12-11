import copy
import json
import tempfile
import unittest
from pathlib import Path
from autoppl.core import Gesture, Observation, Project, replay, save_new

ROOT = Path(__file__).resolve().parents[1]

class CoreTests(unittest.TestCase):
    def fixture(self, name='daily'):
        return json.loads((ROOT / 'examples' / (name+'.json')).read_text())

    def run_case(self, data):
        with tempfile.TemporaryDirectory() as folder:
            result = replay(data, folder)
            stored = json.loads(next(Path(folder).rglob('report.json')).read_text())
            self.assertEqual(result, stored)
            return result

    def test_daily_keeps_completion_unknown(self):
        result=self.run_case(self.fixture())
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['data']['percent'],62)
        self.assertIsNone(result['daily_completed'])
        self.assertFalse(result['actual_input_sent'])

    def test_missing_daily_field_partial(self):
        data=self.fixture();data['steps'][4]['observation']['fields']={}
        self.assertEqual(self.run_case(data)['status'],'partial')

    def test_item_quantity_unknown(self):
        result=self.run_case(self.fixture('item'))
        self.assertEqual(result['status'],'completed')
        self.assertIsNone(result['data']['quantity'])

    def test_wrong_item_blocks(self):
        data=self.fixture('item');data['steps'][2]['observation']['fields']['name']='番茄'
        data['steps'][2]['expect_action']=None
        self.assertEqual(self.run_case(data)['status'],'blocked')

    def test_return_failure_preserves_data(self):
        data=self.fixture();data['steps'][-1]['observation']['page']='unknown'
        result=self.run_case(data)
        self.assertEqual(result['data']['circles'],5)
        self.assertFalse(result['returned_to_world'])
        self.assertEqual(result['status'],'blocked')

    def test_exhaustion_partial(self):
        data=self.fixture();data['steps']=data['steps'][:2]
        self.assertEqual(self.run_case(data)['status'],'partial')

    def test_stale_or_cross_session(self):
        for kwargs, now in [({'session':'other'},1),({},30),({'epoch':1},1)]:
            fields=dict(id='o',session='s',page='world',at=1,controls=['open_bag']);fields.update(kwargs)
            p=Project('M24','s','apple')
            self.assertIsNone(p.advance(Observation(**fields),now))
            self.assertEqual(p.status,'blocked')

    def test_pending_never_repeats(self):
        p=Project('M24','s','apple')
        first=p.advance(Observation('1','s','world',1,controls=['open_bag']),1)
        self.assertIsNotNone(first)
        self.assertIsNone(p.advance(Observation('2','s','world',2,controls=['open_bag']),2))
        self.assertEqual(p.sequence,1)
        self.assertIsNone(p.advance(Observation('3','s','world',12,controls=['open_bag']),12))
        self.assertEqual(p.status,'partial')

    def test_pause_resume_invalidates(self):
        p=Project('M24','s','apple');p.control('pause')
        self.assertIsNone(p.advance(Observation('1','s','world',1),1))
        p.control('resume');self.assertEqual(p.epoch,1)
        p.advance(Observation('2','s','world',2),2)
        self.assertEqual(p.status,'blocked')

    def test_stop(self):
        p=Project('M39','s');p.control('stop')
        self.assertIsNone(p.advance(Observation('1','s','world',1),1))
        self.assertEqual(p.status,'stopped')

    def test_gestures(self):
        Gesture('drag','rod',1,[[0,0],[1,1]],'submit').validate({'drag'})
        for g in [Gesture('hold','rod',10),Gesture('drag','rod',1,[[0,0],[2,1]]),Gesture('concurrent','rod')]:
            with self.assertRaises(ValueError):g.validate({'hold','drag'})

    def test_duplicate_control(self):
        p=Project('M24','s','apple')
        p.advance(Observation('1','s','world',1,controls=['open_bag','open_bag']),1)
        self.assertEqual(p.status,'blocked')

    def test_report_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'report.json';save_new(path,{'x':1})
            with self.assertRaises(FileExistsError):save_new(path,{'x':2})

    def test_invalid_percent(self):
        data=self.fixture();data['steps'][2]['observation']['fields']['percent']=101
        data['steps'][2]['expect_action']=None
        self.assertEqual(self.run_case(data)['status'],'blocked')

    def test_behavior_pages_merge_with_provenance(self):
        data=self.fixture()
        original=data['steps'][3]
        categories=original['observation']['fields']['categories']
        first=copy.deepcopy(original);second=copy.deepcopy(original)
        first['observation']['fields']['categories']={'生活玩法':categories['生活玩法']}
        first['observation']['controls']=['next_behavior'];first['expect_action']='next_behavior'
        second['observation']['id']='3b';second['observation']['at']=4.5
        second['observation']['fields']['categories']={k:v for k,v in categories.items() if k!='生活玩法'}
        data['steps'][3:4]=[first,second]
        result=self.run_case(data)
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['sources']['categories:生活玩法']['observation'],'3')

    def test_cli_contract(self):
        import subprocess, sys
        with tempfile.TemporaryDirectory() as folder:
            command=[sys.executable,'-m','autoppl','replay',str(ROOT/'examples/daily.json'),'--output',folder]
            result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['mode'],'replay')
            mirror=[sys.executable,'-m','autoppl','mirror','--project','M39','--session','s','--output',folder]
            message={'observation':{'id':'live-1','session':'s','page':'world','epoch':0,'fields':{'idle':True},'controls':[],'evidence':'live_annotation','reference':'test-constructed input'}}
            result=subprocess.run(mirror,cwd=ROOT,input=json.dumps(message)+'\n',capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout.splitlines()[-1])['mode'],'mirror-assisted')

if __name__=='__main__':unittest.main()
