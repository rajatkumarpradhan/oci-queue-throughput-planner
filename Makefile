.PHONY: test plan fmt tf-init tf-test check

test:
	python3 -m unittest discover -s tests -t . -v

plan:
	python3 -m throughput.cli samples/queue.json --backlog 50000 --fail-on high || test $$? -eq 2

fmt:
	cd terraform && terraform fmt -check -recursive .

tf-init:
	cd terraform && terraform init -backend=false -input=false

tf-test: tf-init
	cd terraform && terraform test

check: test plan tf-test
