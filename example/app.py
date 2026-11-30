import argparse

from policy import decision


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("attempts", type=int)
    args = parser.parse_args()
    print(decision(args.attempts))


if __name__ == "__main__":
    main()
