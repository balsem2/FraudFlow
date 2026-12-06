import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from fraudflow.ec2_producer import run


class EC2ProducerTests(unittest.TestCase):
    def test_restart_preserves_ids_filters_labels_and_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            data, checkpoint = Path(folder)/'data.csv', Path(folder)/'checkpoint.json'
            data.write_text("step,customer,age,gender,zipcodeOri,merchant,zipMerchant,category,amount,fraud\n"
                "143,'c','3','F','1','m','1','cat',10,0\n"
                "144,'c','3','F','1','m','1','cat',20,1\n"
                "145,'c','3','F','1','m','1','cat',30,0\n")
            client = MagicMock()
            run(data, checkpoint, 'queue', 'run', client, limit=1, interval=0)
            run(data, checkpoint, 'queue', 'run', client, limit=1, interval=0)
            self.assertEqual(client.send_message.call_count, 1)
            run(data, checkpoint, 'queue', 'run', client, limit=2, interval=0)
            payloads = [json.loads(c.kwargs['MessageBody']) for c in client.send_message.call_args_list]
            self.assertEqual(len(payloads), 2)
            self.assertNotEqual(payloads[0]['transaction_id'], payloads[1]['transaction_id'])
            self.assertNotIn('fraud', payloads[0])
            self.assertEqual(payloads[0]['customer'], 'c')
            with self.assertRaises(ValueError):
                run(data, checkpoint, 'queue', 'different-run', client, interval=0)

    def test_failed_send_retries_identical_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            data, checkpoint = Path(folder)/'data.csv', Path(folder)/'checkpoint.json'
            data.write_text("step,customer,age,gender,zipcodeOri,merchant,zipMerchant,category,amount,fraud\n"
                "144,c,3,F,1,m,1,cat,20,1\n")
            client = MagicMock()
            client.send_message.side_effect = [RuntimeError('network'), {}]
            with self.assertRaises(RuntimeError):
                run(data, checkpoint, 'queue', 'run', client, interval=0)
            run(data, checkpoint, 'queue', 'run', client, interval=0)
            self.assertEqual(client.send_message.call_args_list[0], client.send_message.call_args_list[1])

    def test_repeat_replays_with_unique_ids_and_resumes_pending_send(self):
        with tempfile.TemporaryDirectory() as folder:
            data, checkpoint = Path(folder)/'data.csv', Path(folder)/'checkpoint.json'
            data.write_text("step,customer,age,gender,zipcodeOri,merchant,zipMerchant,category,amount,fraud\n"
                "144,c,3,F,1,m,1,cat,20,1\n"
                "145,c,3,F,1,m,1,cat,30,0\n")
            client = MagicMock()
            client.send_message.side_effect = [None, None, None, RuntimeError('pause')]

            with self.assertRaisesRegex(RuntimeError, 'pause'):
                run(data, checkpoint, 'queue', 'run', client, limit=0, interval=0, repeat=True)

            attempts = [
                json.loads(call.kwargs['MessageBody'])
                for call in client.send_message.call_args_list
            ]
            self.assertEqual(len({item['transaction_id'] for item in attempts}), 4)
            self.assertNotEqual(attempts[0]['transaction_id'], attempts[2]['transaction_id'])
            self.assertEqual(json.loads(checkpoint.read_text())['cycle'], 1)

            retry_client = MagicMock()
            state = run(data, checkpoint, 'queue', 'run', retry_client,
                        limit=4, interval=0, repeat=True)
            self.assertEqual(retry_client.send_message.call_count, 1)
            self.assertEqual(
                retry_client.send_message.call_args.kwargs['MessageBody'],
                client.send_message.call_args_list[-1].kwargs['MessageBody'],
            )
            self.assertEqual(state['sent'], 4)
