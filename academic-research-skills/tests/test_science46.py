"""Offline controls for direction, scope, archive identity, and section mapping."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src/common/scripts'))
import science46 as S
import research_commitment as C


class CounterEvidence(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.phase = self.put("phase.json", {"scope": "full", "workflow_version": "4.6.0"})
        self.plan = dict(claim="A higher utility than the simple control", unit="cohort",
                         independence="group by household", baseline="fixed mean",
                         falsifier="Change the denominator and repeat")
        self.design = self.put("design.md", "\n".join(self.plan.values()))
        self.data = self.put("evidence.csv", "Setting,Result\nPrimary,12\nMatched,8")

    def put(self, name, obj):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(obj if type(obj) is str else json.dumps(obj), encoding="utf-8")
        return path

    def ref(self, path):
        return {"path": str(path), "sha256": S.digest(path)}

    def begin(self, k, parents=(), forced=False):
        st = dict(id=k, capability=k, purpose="formal", inputs=[self.ref(self.data)],
                  v4=dict(dir=str(self.root/k), parents=list(parents), execution=k==S.ROBUST),
                  phase={"path": str(self.phase)})
        report = {}
        S.attach_template(st,report,force=forced)
        self.put(k+"/begin.json",st)
        return st,report

    def end(self, st, report, product):
        out = S.check(st,[product],report)
        key=st['capability']
        return self.ref(self.put(key+"/finish.json",dict(capability=key,step_id=key,science=out)))

    def test_section_alias_still_requires_exact_local_quote(self):
        quote="We grouped the devices by site."
        doc=self.put("story.md", "# 3. Sensor measurements and laboratory validation experiments\n## 4.1 Devices\n"+
                     quote+"\n# Results\nWe obtained the following estimates.")
        manuscript=C._ref(self.root, doc.name)
        place=dict(path=doc.name,quote=quote)
        self.assertEqual(C._location(self.root,manuscript,place,"methods"),place)
        for section in (None,"Results"):
            with self.assertRaises(C.CommitmentError):
                C._location(self.root,manuscript,dict(place,section=section,
                            quote="We obtained the following estimates."),"methods")

    def test_control_direction(self):
        a=S.example()
        self.assertTrue(S.evaluate(a)["reversal"])
        a['direction']='lower'
        self.assertEqual(S.evaluate(a)['gains']['primary'],-2)
        a["variants"][1]["estimate"]=10
        self.assertTrue(S.evaluate(a)["baseline_not_beaten"])
        a["variants"][1]["estimate"]=float("nan")
        with self.assertRaises(ValueError):
            S.evaluate(a)

    def test_overlap_is_by_id(self):
        self.assertEqual(S.overlap(dict(train=[1, 1, 2], test=['1',3], external=[1,4])),
                         {"shared":1,"unique":4})
        self.assertFalse(S.overlap(dict(train=[1,1,2],test=[3]))['shared'])
        with self.assertRaises(ValueError):
            S.overlap(dict(train=[],test=[1]))

    def test_nonunique_feasible_and_bad_solutions(self):
        args=dict(matrix=[[1,1,0]],targets=[2],max_relative_error=.02,
                  absolute_tolerance=1e-9,reference=[1,1,1])
        self.assertTrue(S.solution_ok([1,1,1],**args))
        self.assertTrue(S.solution_ok([1.01,.99,1.01],**args))
        self.assertFalse(S.solution_ok([0,0,0],**args))
        self.assertFalse(S.solution_ok([1,1,0],**args))
        self.assertFalse(S.solution_ok([0,0,0],[[1,-1,0]],[0],.02,reference=[1,1,1]))
        with self.assertRaises(ValueError):
            S.solution_ok([1,True,1],**args)
        obj=S.example()
        obj["optimization"]=dict(args,coefficients=[1,1,1],invalid_coefficients=[0,0,0])
        self.assertEqual(S.evaluate(obj)["checked_constraints"],1)
        obj["optimization"]["invalid_coefficients"]=[1,1,1]
        with self.assertRaises(ValueError):
            S.evaluate(obj)

    def test_bound_inputs(self):
        obj=S.example()
        for key,x in (("invalid",12),("expected",9),("tolerance",-1)):
            with self.assertRaises(ValueError):
                S.evaluate(dict(obj,control=dict(obj["control"],**{key:x})))
        with self.assertRaises(ValueError):
            S.evaluate(dict(obj,level="recomputed"))

    def test_negative_statements_and_real_overclaims(self):
        pairs=[("overlap","We have independent samples."),
               ("related_actions","It generalizes to unseen actions."),
               ("reversal","The method always improves precision."),
               ("proxy","The score provides direct validation."),
               ("simulation","可直接部署。"),("mixed_methods","同法验证。"),
               ("shared_calendar","独立验证。"),("archived_replay","We retrained our model.")]
        for kind,text in pairs:
            self.assertTrue(S.scan_text(text,[kind]))
        self.assertFalse(S.scan_text("No independent samples. We cannot claim real-world deployment. "
                                     "We trained offline stopping policies. We independently sampled pairs.",
                                     ["simulation","overlap","archived_replay"]))
        self.assertTrue(S.scan_text("No consistent advantage. Yet it always improves precision.", ["reversal"]))

    def test_stale_archive_and_missing_workbook(self):
        p=self.root/"bundle.zip"
        with zipfile.ZipFile(p,"w") as z:
            z.writestr("code/run.py","pass")
            z.writestr("raw.xlsx",b"example")
        receipt=S.bundle_receipt(p)
        S.verify_bundle(p,receipt,required=["raw.xlsx"])
        with self.assertRaises(ValueError):
            S.verify_bundle(p,receipt,required=["quality.xlsx"])
        with zipfile.ZipFile(p,"w") as z:
            z.writestr("code/run.py","pass")
        with self.assertRaises(ValueError):
            S.verify_bundle(p,receipt)
        with zipfile.ZipFile(p,"w") as z:
            z.writestr("../example","bad")
        with self.assertRaises(ValueError):
            S.bundle_receipt(p)

    def test_full_step_order_and_boundary(self):
        with self.assertRaises(ValueError):
            self.begin(S.WRITING)
        st,w=self.begin(S.DESIGN)
        w["science"].update(plan=self.plan, design_file=str(self.design))
        design=self.end(st,w,self.design)
        st,w=self.begin(S.ROBUST,[design])
        result=self.put("result.json",S.example())
        w["science"].update(results=str(result),source_quote="Primary,12")
        self.put(S.ROBUST+"/run.json",dict(step=S.ROBUST,check=dict(passed=True),outputs=[self.ref(result)]))
        robustness=self.end(st,w,result)
        st,w=self.begin(S.WRITING,[robustness])
        paper=self.put("paper.md","This result is exploratory. The comparison changed direction.")
        w['story']=dict(manuscript=str(paper))
        w["science"].update(decision="supported",boundary="The comparison changed direction.")
        with self.assertRaises(ValueError):
            self.end(st,w,paper)
        w["science"]["decision"]="bounded"
        self.end(st,w,paper)
        letter=self.put("cover.txt","This method consistently improves performance.")
        with self.assertRaises(ValueError):
            S.check(st,[paper,letter],w)
        result.write_text("{}")
        with self.assertRaises(ValueError):
            S.check(st,[paper],w)

    def test_focused_policy_and_legacy(self):
        self.put("phase.json", {"scope":"focused"})
        st,w=self.begin(S.WRITING)
        self.assertNotIn("science",w)
        paper=self.put("paper.txt","此方法普遍优于所有对照。")
        with self.assertRaises(ValueError):
            S.check(st,[paper],w)
        self.assertIsNone(S.check({"v4":{}},[],{}))
        st,w=self.begin(S.WRITING,forced=True)
        self.assertIn("results",w["science"])
        with self.assertRaises(ValueError):
            S.check(st,[paper],w)

    def test_qualitative_distinct(self):
        obj=dict(schema="science-qualitative-1",explanation="main explanatory account",
                 rival="other explanatory account",counterexample="an observed discordant case",
                 limit="single city only")
        self.assertEqual(S.qualitative(obj)["level"],"qualitative")
        with self.assertRaises(ValueError):
            S.qualitative(dict(obj,rival=obj['explanation']))


if __name__=="__main__":
    unittest.main()
