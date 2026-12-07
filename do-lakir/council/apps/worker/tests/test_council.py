"""Tests for the Do Lakir Council.

Run from the council directory:

    bash tools/uv.sh run --all-packages pytest apps/worker/tests -q

The deterministic auditor is exercised directly. The model-backed auditors are stubbed at
the plugin boundary, so the tests describe orchestration: which findings survive
adjudication, what happens to a finding the adjudicator never rules on, and whether a
struck finding is reported rather than dropped.
"""

from __future__ import annotations

import pytest

from worker.workflows import council
from worker.workflows.council import (
    Adjudication,
    AdjudicationReport,
    Claim,
    ContradictionPair,
    ContradictionReport,
    CouncilInput,
    CouncilOutput,
    DoLakirCouncil,
    MeaningReport,
    MeaningVerdict,
    audit_contradictions,
    audit_meaning,
    audit_shape,
    batches,
    ends_on_function_word,
    group_by_feature,
)

HEALTHY = [
    Claim(rule_id="r1", feature="Heart Line", condition="the heart line is broken",
          result="the person will experience setbacks in love",
          quote="If the heart line is broken, it means that the person will experience "
                "setbacks in love.",
          page=12),
    Claim(rule_id="r2", feature="Heart Line", condition="the heart line is chained",
          result="the person is emotionally guarded",
          quote="A chained heart line indicates that the person is emotionally guarded.",
          page=13),
]

BROKEN = [
    Claim(rule_id="r3", feature="Forehead", condition="the mark that",
          result="destined for.",
          quote="The forehead carries a mark that reveals what a person is destined for.",
          page=20),
]


def claims(*rule_ids: str) -> list[Claim]:
    return [claim for claim in HEALTHY + BROKEN if claim.rule_id in rule_ids]


class TestPureHelpers:
    def test_batches_splits_evenly_and_keeps_the_remainder(self):
        assert [len(batch) for batch in batches(list(range(7)), 3)] == [3, 3, 1]

    def test_groups_only_features_with_more_than_one_claim(self):
        claims_ = HEALTHY + [HEALTHY[0].model_copy(update={"rule_id": "r9",
                                                          "feature": "Alone"})]
        groups = group_by_feature(claims_)
        features = [[claim.feature for claim in group] for group in groups]
        assert features == [["Heart Line", "Heart Line"]]

    def test_a_function_word_at_the_end_is_detected(self):
        assert ends_on_function_word("destined for.")
        assert ends_on_function_word("a poor relationship with")

    def test_a_normal_result_is_not_flagged(self):
        assert not ends_on_function_word("the person experiences setbacks")

    def test_payload_carries_every_field(self):
        payload = council.claims_payload(HEALTHY)
        for key in ("rule_id", "feature", "condition", "result", "quote", "page"):
            assert f'"{key}"' in payload


class TestShapeAuditor:
    @pytest.mark.asyncio
    async def test_a_cut_result_is_a_defect(self):
        findings = await audit_shape(BROKEN)
        reasons = " ".join(finding.reason for finding in findings)
        assert "cut mid-phrase" in reasons

    @pytest.mark.asyncio
    async def test_a_healthy_claim_raises_nothing(self):
        assert await audit_shape(HEALTHY) == []

    @pytest.mark.asyncio
    async def test_an_empty_result_is_a_defect(self):
        claim = HEALTHY[0].model_copy(update={"rule_id": "r4", "result": "  "})
        findings = await audit_shape([claim])
        assert any("result is empty" in finding.reason for finding in findings)

    @pytest.mark.asyncio
    async def test_a_condition_equal_to_the_quote_is_not_a_claim_defect(self):
        """One corpus stores both as a single clause; flagging it per claim is 435/435 noise."""
        claim = HEALTHY[0].model_copy(update={"rule_id": "r5"})
        claim = claim.model_copy(update={"condition": claim.quote})
        assert await audit_shape([claim]) == []


class StubModels:
    """Stands in for the model call. Records how often it was asked."""

    def __init__(self, meanings=None, contradictions=None, rulings=None):
        self.meanings = meanings or {}
        self.contradictions = contradictions or []
        self.rulings = rulings
        self.calls = 0

    async def __call__(self, model, request):
        self.calls += 1
        if model is MeaningReport:
            return MeaningReport(verdicts=[
                MeaningVerdict(rule_id=rule_id, faithful=False, reason=reason)
                for rule_id, reason in self.meanings.items()])
        if model is ContradictionReport:
            return ContradictionReport(pairs=[
                ContradictionPair(**pair) for pair in self.contradictions])
        raise AssertionError(f"unexpected model {model}")


class FakeChunk:
    """A content chunk as the API returns it: `text` for the answer, `thinking` for the rest."""

    def __init__(self, text=None, thinking=None):
        if text is not None:
            self.text = text
        if thinking is not None:
            self.thinking = thinking


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeResponse:
    def __init__(self, message):
        self.choices = [type("Choice", (), {"message": message})()]


class TestContentShapes:
    def test_a_plain_string_answer_is_used_as_is(self):
        assert council.content_text(FakeMessage('{"a": 1}')) == '{"a": 1}'

    def test_a_list_of_chunks_keeps_only_the_answer_text(self):
        message = FakeMessage([FakeChunk(thinking=[FakeChunk(text="reasoning here")]),
                               FakeChunk(text='{"verdicts": []}')])
        assert council.content_text(message) == '{"verdicts": []}'

    def test_reasoning_is_never_taken_as_the_answer(self):
        message = FakeMessage([FakeChunk(thinking=[FakeChunk(text='{"fake": true}')])])
        assert council.content_text(message) == ""

    def test_a_fenced_reply_is_decoded(self):
        assert council.json_values('```json\n{"a": 1}\n```') == [{"a": 1}]

    def test_prose_around_the_object_is_dropped(self):
        assert council.json_values('Here you go: {"a": 1} hope that helps') == [{"a": 1}]

    def test_a_reply_with_no_object_decodes_to_nothing(self):
        assert council.json_values("no json at all") == []


class TestReplyMerging:
    def test_a_single_object_is_passed_through(self):
        values = council.json_values('{"verdicts": [{"rule_id": "a"}]}')
        assert council.merge_values(values, MeaningReport) == values[0]

    def test_two_objects_sharing_a_list_field_are_joined(self):
        values = council.json_values('{"verdicts": [{"rule_id": "a"}]}'
                                     '{"verdicts": [{"rule_id": "b"}]}')
        merged = council.merge_values(values, MeaningReport)
        assert [verdict["rule_id"] for verdict in merged["verdicts"]] == ["a", "b"]

    def test_one_object_per_item_is_collected_under_the_list_field(self):
        values = council.json_values('{"rule_id": "a", "faithful": true, "reason": "x"}\n'
                                     '{"rule_id": "b", "faithful": false, "reason": "y"}')
        report = MeaningReport.model_validate(council.merge_values(values, MeaningReport))
        assert [verdict.rule_id for verdict in report.verdicts] == ["a", "b"]

    def test_an_array_of_items_is_placed_under_the_list_field(self):
        values = council.json_values('[{"rule_id": "a", "other_rule_id": "b", "reason": "x"}]')
        report = ContradictionReport.model_validate(
            council.merge_values(values, ContradictionReport))
        assert report.pairs[0].rule_id == "a"

    def test_prose_between_objects_does_not_stop_the_second(self):
        values = council.json_values('{"verdicts": [{"rule_id": "a"}]}\n'
                                     'Here is the rest:\n{"verdicts": [{"rule_id": "b"}]}')
        merged = council.merge_values(values, MeaningReport)
        assert [verdict["rule_id"] for verdict in merged["verdicts"]] == ["a", "b"]

    def test_no_value_at_all_merges_to_nothing(self):
        assert council.merge_values([], MeaningReport) == {}

    def test_an_empty_array_mean_the_auditor_found_nothing(self):
        """A real run died twice here: the model said `[]`, which was read as a bad reply."""
        values = council.json_values("[]")
        report = ContradictionReport.model_validate(
            council.merge_values(values, ContradictionReport))
        assert report.pairs == []

    def test_an_empty_object_means_the_auditor_found_nothing(self):
        values = council.json_values("{}")
        report = ContradictionReport.model_validate(
            council.merge_values(values, ContradictionReport))
        assert report.pairs == []

    def test_an_array_of_words_is_not_read_as_nothing_found(self):
        """Silently passing a malformed reply is worse than failing on it."""
        values = council.json_values('["all consistent"]')
        with pytest.raises(Exception):
            ContradictionReport.model_validate(
                council.merge_values(values, ContradictionReport))


class TestAsk:
    """`ask` end to end: chunks in, a validated report out."""

    @pytest.mark.asyncio
    async def test_a_reply_split_into_several_objects_is_parsed(self, monkeypatch):
        reply = ('{"verdicts": [{"rule_id": "a", "faithful": true, "reason": "x"}]}'
                 '{"verdicts": [{"rule_id": "b", "faithful": false, "reason": "y"}]}')
        message = FakeMessage([FakeChunk(thinking=[FakeChunk(text="weighing it up")]),
                               FakeChunk(text=reply)])

        async def fake_complete(request):
            return FakeResponse(message)

        monkeypatch.setattr(council, "mistralai_chat_complete", fake_complete)
        report = await council.ask(MeaningReport, None)
        assert [(verdict.rule_id, verdict.faithful) for verdict in report.verdicts] == [
            ("a", True), ("b", False)]

    @pytest.mark.asyncio
    async def test_reasoning_alone_is_not_a_reply(self, monkeypatch):
        message = FakeMessage([FakeChunk(thinking=[FakeChunk(text='{"verdicts": []}')])])

        async def fake_complete(request):
            return FakeResponse(message)

        monkeypatch.setattr(council, "mistralai_chat_complete", fake_complete)
        with pytest.raises(ValueError, match="no JSON"):
            await council.ask(MeaningReport, None)

    @pytest.mark.asyncio
    async def test_a_prose_reply_names_what_it_said(self, monkeypatch):
        async def fake_complete(request):
            return FakeResponse(FakeMessage("These claims are consistent with one another."))

        monkeypatch.setattr(council, "mistralai_chat_complete", fake_complete)
        with pytest.raises(ValueError, match="consistent with one another"):
            await council.ask(ContradictionReport, None)

    @pytest.mark.asyncio
    async def test_no_choices_is_refused(self, monkeypatch):
        async def fake_complete(request):
            return type("Response", (), {"choices": []})()

        monkeypatch.setattr(council, "mistralai_chat_complete", fake_complete)
        with pytest.raises(ValueError, match="no choices"):
            await council.ask(MeaningReport, None)


async def run_council(monkeypatch, claims_, stub, rulings=None):
    monkeypatch.setattr(council, "ask", stub)

    async def fake_adjudicate(findings):
        if rulings is not None:
            return rulings(findings)
        return [Adjudication(rule_id=f.rule_id, auditor=f.auditor, uphold=True,
                             reason="holds") for f in findings]

    monkeypatch.setattr(council, "adjudicate", fake_adjudicate)
    result = await DoLakirCouncil().run(CouncilInput(claims=claims_))
    return result if isinstance(result, CouncilOutput) else CouncilOutput.model_validate(result)


class TestCouncil:
    @pytest.mark.asyncio
    async def test_clean_claims_produce_no_findings(self, monkeypatch):
        stub = StubModels()
        output = await run_council(monkeypatch, HEALTHY, stub)
        assert output.findings == []
        assert output.struck == []
        assert "nothing to adjudicate" in (output.adjudication_skipped_reason or "")
        assert output.claims_reviewed == 2

    @pytest.mark.asyncio
    async def test_a_model_that_never_runs_still_reports_the_shape_defect(self, monkeypatch):
        stub = StubModels()
        output = await run_council(monkeypatch, BROKEN, stub)
        assert [finding.auditor for finding in output.findings] == ["shape"]

    @pytest.mark.asyncio
    async def test_a_struck_finding_leaves_the_report_but_is_recorded(self, monkeypatch):
        stub = StubModels(meanings={"r1": "the result adds a claim"})

        def rulings(findings):
            return [Adjudication(rule_id=f.rule_id, auditor=f.auditor, uphold=False,
                                 reason="the auditor misread the sentence") for f in findings]

        output = await run_council(monkeypatch, HEALTHY, stub, rulings)
        assert output.findings == []
        assert [item.rule_id for item in output.struck] == ["r1"]
        assert "misread" in output.struck[0].reason

    @pytest.mark.asyncio
    async def test_an_upheld_finding_survives(self, monkeypatch):
        stub = StubModels(meanings={"r1": "the result adds a claim"})
        output = await run_council(monkeypatch, HEALTHY, stub)
        assert [finding.rule_id for finding in output.findings] == ["r1"]

    @pytest.mark.asyncio
    async def test_a_finding_the_adjudicator_ignores_is_kept_and_counted(self, monkeypatch):
        stub = StubModels(meanings={"r1": "the result adds a claim"})

        def rulings(findings):
            return []

        output = await run_council(monkeypatch, HEALTHY, stub, rulings)
        assert [finding.rule_id for finding in output.findings] == ["r1"]
        assert output.adjudicator_omissions == 1

    @pytest.mark.asyncio
    async def test_contradictions_run_only_when_a_feature_has_two_claims(self, monkeypatch):
        stub = StubModels(contradictions=[
            {"rule_id": "r1", "other_rule_id": "r2",
             "reason": "one says setbacks, the other says none can occur"}])
        output = await run_council(monkeypatch, HEALTHY, stub)
        assert "contradiction" in output.auditors_run
        assert any(f.auditor == "contradiction" for f in output.findings)

    @pytest.mark.asyncio
    async def test_a_single_claim_skips_the_contradiction_auditor(self, monkeypatch):
        stub = StubModels()
        output = await run_council(monkeypatch, [HEALTHY[0]], stub)
        assert "contradiction" not in output.auditors_run

    @pytest.mark.asyncio
    async def test_a_pair_naming_an_unknown_claim_is_discarded(self, monkeypatch):
        stub = StubModels(contradictions=[
            {"rule_id": "r1", "other_rule_id": "nope", "reason": "invented"}])
        output = await run_council(monkeypatch, HEALTHY, stub)
        assert output.findings == []

    @pytest.mark.asyncio
    async def test_the_meaning_auditor_is_stubbed_in_place(self, monkeypatch):
        stub = StubModels()
        await run_council(monkeypatch, HEALTHY, stub)
        assert stub.calls >= 1
