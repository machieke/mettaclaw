// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IERC20 {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
}

contract OmegaClawSubscription {
    struct Plan {
        uint256 priceASI;
        uint32 periodSeconds;
        bool enabled;
    }

    struct Entitlement {
        bytes32 planId;
        uint64 startsAt;
        uint64 endsAt;
    }

    address public immutable owner;
    IERC20 public immutable asiToken;
    address public immutable treasury;

    mapping(bytes32 => Plan) public plans;
    mapping(address => Entitlement) public entitlements;

    event PlanUpdated(bytes32 indexed planId, uint256 priceASI, uint32 periodSeconds, bool enabled);
    event SubscriptionPurchased(
        address indexed user,
        bytes32 indexed planId,
        uint256 amountASI,
        uint64 startsAt,
        uint64 endsAt,
        bytes32 indexed txRef
    );
    event SubscriptionCanceled(address indexed user, bytes32 indexed planId, uint64 canceledAt, bytes32 indexed txRef);

    error NotOwner();
    error PlanMissing();
    error PlanDisabled();
    error InvalidPeriod();
    error TokenTransferFailed();

    constructor(address asiTokenAddress, address treasuryAddress) {
        owner = msg.sender;
        asiToken = IERC20(asiTokenAddress);
        treasury = treasuryAddress;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    function upsertPlan(bytes32 planId, uint256 priceASI, uint32 periodSeconds, bool enabled) external onlyOwner {
        if (periodSeconds == 0) revert InvalidPeriod();
        plans[planId] = Plan({priceASI: priceASI, periodSeconds: periodSeconds, enabled: enabled});
        emit PlanUpdated(planId, priceASI, periodSeconds, enabled);
    }

    function purchase(bytes32 planId, bytes32 txRef) external {
        Plan memory plan = plans[planId];
        if (plan.periodSeconds == 0) revert PlanMissing();
        if (!plan.enabled) revert PlanDisabled();

        bool ok = asiToken.transferFrom(msg.sender, treasury, plan.priceASI);
        if (!ok) revert TokenTransferFailed();

        Entitlement memory current = entitlements[msg.sender];
        uint64 startsAt = uint64(block.timestamp);
        if (current.endsAt > startsAt) {
            startsAt = current.endsAt;
        }
        uint64 endsAt = startsAt + uint64(plan.periodSeconds);

        entitlements[msg.sender] = Entitlement({planId: planId, startsAt: startsAt, endsAt: endsAt});
        emit SubscriptionPurchased(msg.sender, planId, plan.priceASI, startsAt, endsAt, txRef);
    }

    function cancel(bytes32 txRef) external {
        Entitlement memory current = entitlements[msg.sender];
        if (current.planId == bytes32(0)) revert PlanMissing();

        entitlements[msg.sender] = Entitlement({
            planId: current.planId,
            startsAt: current.startsAt,
            endsAt: uint64(block.timestamp)
        });
        emit SubscriptionCanceled(msg.sender, current.planId, uint64(block.timestamp), txRef);
    }

    function entitlementOf(address user) external view returns (bytes32 planId, uint64 startsAt, uint64 endsAt) {
        Entitlement memory e = entitlements[user];
        return (e.planId, e.startsAt, e.endsAt);
    }
}
