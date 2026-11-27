import random
import unittest
from identity_oracle import adjudicate
from sorted_join import compare_with_oracle


class SortedJoinTests(unittest.TestCase):
    def test_known_ordinals_nonordinal_groups_and_nonfinite(self):
        inputs=([101.,202.,float("nan"),301.],[301,202,101,999],[14,90],[90,-1,14,-1],[2,0],[0,1],[1,2])
        result=compare_with_oracle(inputs,adjudicate(*inputs))
        self.assertEqual(result["rows_compared"],4)

    def test_unsafe_or_ambiguous_inputs_both_hold(self):
        fixtures=[
            ([1.,1.],[1],[7],[7],[0],[0],[1]),
            ([1.],[1,1],[7],[7,7],[0,1],[0],[2]),
            ([float(2**53)],[2**53],[7],[7],[0],[0],[1]),
            ([1.],[1],[7],[-1],[0],[0],[1]),
            ([1.],[1],[7],[7],[0],[0],[0]),
            ([2.],[1],[7],[7],[0],[0],[1]),
            ([1.],[1],[2**64],[2**64],[0],[0],[1]),
        ]
        for inputs in fixtures:
            with self.subTest(inputs=repr(inputs)):
                result=compare_with_oracle(inputs,adjudicate(*inputs))
                self.assertEqual(result["crosswalk_status"],"HOLD")

    def test_200_random_complete_custody_fixtures(self):
        rng=random.Random(20261127)
        for _ in range(200):
            n=rng.randrange(0,35)
            snapshot=rng.sample(range(100,100000),n)
            groups=rng.sample(range(1000000,2000000),rng.randrange(0,9))
            assignments=[rng.choice([-1]+groups) for _ in snapshot]
            flat=[]; starts=[]; ends=[]
            for group in groups:
                starts.append(len(flat))
                flat.extend(i for i,g in enumerate(assignments) if g==group)
                ends.append(len(flat))
            chosen=rng.sample(snapshot,rng.randrange(n+1))
            release=[float(x) for x in chosen]+[float("nan")]
            inputs=(release,snapshot,groups,assignments,flat,starts,ends)
            with self.subTest(n=n):
                self.assertEqual(compare_with_oracle(inputs,adjudicate(*inputs))["crosswalk_status"],"PASS")


if __name__ == "__main__":
    unittest.main(verbosity=2)
