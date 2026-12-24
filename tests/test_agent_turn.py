import json

import pytest

import agent_turn


def test_decision_limits():
    cfg = dict(provider="local_vllm",model="fixture",base_url="http://localhost:8000")
    body = dict(action="turn",destination=agent_turn.destination(cfg)["destination"],confirmed=True,packet={"round":1})
    def never(_):
        pytest.fail("unexpected model request")
    for changes in ({"confirmed":False},{"packet":{"round":7}},{"packet":{"round":1,"question":"x"*48000}}):
        with pytest.raises(ValueError):
            agent_turn.decide({**body,**changes},cfg,never)
    with pytest.raises(ValueError):
        agent_turn.decide(body,{**cfg,"base_url":"http://localhost:9000"},never)
    call = {"name":"get_workspace_state","args":{}}
    for decision in ({"answer":""},{"calls":[call]*3},{"calls":[call],"answer":"ambiguous"}):
        with pytest.raises(ValueError):
            agent_turn.decide(body,cfg,lambda _:json.dumps(decision))
    with pytest.raises(ValueError):
        agent_turn.decide({**body,"packet":{"round":6}},cfg,lambda _:json.dumps({"calls":[call]}))
