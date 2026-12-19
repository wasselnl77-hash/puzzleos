# containers-policy.json: accept IMAGE:latest only with our signature. Other tags (testing) keep the base rules.
.transports.docker[$s + ":latest"] = [{type: "sigstoreSigned", keyPath: $k, signedIdentity: {type: "matchRepository"}}]
