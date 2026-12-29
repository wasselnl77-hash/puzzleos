# containers-policy.json: accept IMAGE:latest and IMAGE:nvidia only with our signature. Other tags (testing) keep the base rules.
[{type: "sigstoreSigned", keyPath: $k, signedIdentity: {type: "matchRepository"}}] as $signed
| .transports.docker[$s + ":latest"] = $signed
| .transports.docker[$s + ":nvidia"] = $signed
